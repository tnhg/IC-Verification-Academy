// ============================================================================
//  tb_cache_controller.sv
//
//  Self-checking SystemVerilog testbench for the N-way set-associative
//  write-back cache controller.
//
//  Override the organization from the command line to compare configurations
//  at constant total capacity (4 KB):
//      vsim -gNUM_WAYS=1 ...   ->  256 sets x 1 way   (direct-mapped)
//      vsim -gNUM_WAYS=2 ...   ->  128 sets x 2 ways
//      vsim -gNUM_WAYS=4 ...   ->   64 sets x 4 ways  (default)
//      vsim -gNUM_WAYS=8 ...   ->   32 sets x 8 ways
//
//  Scoreboard strategy
//  -------------------
//  `ref_mem` is a golden copy of the whole address space. Every CPU write is
//  applied to it directly; every CPU read is compared against it. Because the
//  cache is write-back, main memory is *allowed* to lag behind ref_mem -- but
//  only for lines still resident and dirty. The final phase evicts every way
//  of every set (by walking a flush region of 2 x cache-capacity worth of
//  distinct tags) and then compares all of main memory against ref_mem, which
//  proves every dirty line was written back with the correct data.
//
//  Memory map (32 KB backing store, 4 KB cache, 16 B blocks):
//      0x0000 - 0x3FFF   test region   (16 KB, many tags per index)
//      0x4000 - 0x5FFF   flush region  (8 KB = 2 x capacity)
// ============================================================================

`timescale 1ns / 1ps

module tb_cache_controller #(
    // Overridable from the simulator command line with -gNUM_WAYS=<n>.
    parameter int NUM_WAYS = 4
);

    // ------------------------------------------------------------------
    // Geometry -- total capacity is held constant as NUM_WAYS varies
    // ------------------------------------------------------------------
    localparam int ADDR_WIDTH  = 32;
    localparam int DATA_WIDTH  = 32;
    localparam int BLOCK_WORDS = 4;

    localparam int TOTAL_LINES = 256;                    // lines in the cache
    localparam int NUM_SETS    = TOTAL_LINES / NUM_WAYS;

    localparam int BYTES_PER_WORD = DATA_WIDTH / 8;                 // 4
    localparam int BLOCK_BYTES    = BLOCK_WORDS * BYTES_PER_WORD;   // 16
    localparam int CACHE_BYTES    = TOTAL_LINES * BLOCK_BYTES;      // 4096

    // Addresses WAY_STRIDE apart share an index but differ in tag.
    localparam int WAY_STRIDE = NUM_SETS * BLOCK_BYTES;

    localparam int MEM_WORDS   = 8192;                   // 32 KB backing store
    localparam int TEST_BYTES  = 16384;                  // 16 KB test region
    localparam int TEST_WORDS  = TEST_BYTES / BYTES_PER_WORD;
    localparam int FLUSH_BASE  = TEST_BYTES;             // 0x4000
    localparam int FLUSH_PASSES = 2 * NUM_WAYS;          // 2x capacity of tags

    localparam int CLK_PERIOD = 10;                      // ns, timescale 1ns

    // ------------------------------------------------------------------
    // DUT connections
    // ------------------------------------------------------------------
    logic                        clk = 1'b0;
    logic                        rst_n;

    logic                        cpu_req;
    logic                        cpu_we;
    logic [ADDR_WIDTH-1:0]       cpu_addr;
    logic [DATA_WIDTH-1:0]       cpu_wdata;
    logic [BYTES_PER_WORD-1:0]   cpu_be;
    logic [DATA_WIDTH-1:0]       cpu_rdata;
    logic                        cpu_ready;

    logic                        mem_req;
    logic                        mem_we;
    logic [ADDR_WIDTH-1:0]       mem_addr;
    logic [DATA_WIDTH-1:0]       mem_wdata;
    logic [DATA_WIDTH-1:0]       mem_rdata;
    logic                        mem_ack;

    logic [31:0]                 stat_hits;
    logic [31:0]                 stat_misses;
    logic [31:0]                 stat_writebacks;

    always #(CLK_PERIOD/2) clk = ~clk;

    cache_controller #(
        .ADDR_WIDTH  (ADDR_WIDTH),
        .DATA_WIDTH  (DATA_WIDTH),
        .BLOCK_WORDS (BLOCK_WORDS),
        .NUM_SETS    (NUM_SETS),
        .NUM_WAYS    (NUM_WAYS)
    ) dut (
        .clk            (clk),
        .rst_n          (rst_n),
        .cpu_req        (cpu_req),
        .cpu_we         (cpu_we),
        .cpu_addr       (cpu_addr),
        .cpu_wdata      (cpu_wdata),
        .cpu_be         (cpu_be),
        .cpu_rdata      (cpu_rdata),
        .cpu_ready      (cpu_ready),
        .mem_req        (mem_req),
        .mem_we         (mem_we),
        .mem_addr       (mem_addr),
        .mem_wdata      (mem_wdata),
        .mem_rdata      (mem_rdata),
        .mem_ack        (mem_ack),
        .stat_hits      (stat_hits),
        .stat_misses    (stat_misses),
        .stat_writebacks(stat_writebacks)
    );

    main_memory #(
        .ADDR_WIDTH    (ADDR_WIDTH),
        .DATA_WIDTH    (DATA_WIDTH),
        .BLOCK_WORDS   (BLOCK_WORDS),
        .MEM_WORDS     (MEM_WORDS),
        .READ_LATENCY  (5),
        .WRITE_LATENCY (3),
        .RANDOM_GAPS   (1)
    ) u_mem (
        .clk       (clk),
        .rst_n     (rst_n),
        .mem_req   (mem_req),
        .mem_we    (mem_we),
        .mem_addr  (mem_addr),
        .mem_wdata (mem_wdata),
        .mem_rdata (mem_rdata),
        .mem_ack   (mem_ack)
    );

    // ------------------------------------------------------------------
    // Scoreboard state
    // ------------------------------------------------------------------
    logic [DATA_WIDTH-1:0] ref_mem [0:MEM_WORDS-1];

    int errors    = 0;
    int checks    = 0;
    int snap_hits = 0;
    int snap_miss = 0;

    // Stats for the random phase only. That phase draws from the testbench
    // thread's own RNG and issues the identical address sequence regardless
    // of NUM_WAYS, so it is the one apples-to-apples workload for comparing
    // associativity across configurations.
    int rand_h = 0;
    int rand_m = 0;

    // Stats for the 3-stream benchmark phase, the workload that actually
    // discriminates between associativities.
    int bench_h = 0;
    int bench_m = 0;

    task automatic check32(input string what,
                           input logic [31:0] got,
                           input logic [31:0] exp);
        checks++;
        if (got !== exp) begin
            errors++;
            $display("  [FAIL] %-34s got=0x%08h exp=0x%08h  (t=%0t)",
                     what, got, exp, $time);
        end
    endtask

    task automatic snap();
        snap_hits = stat_hits;
        snap_miss = stat_misses;
    endtask

    task automatic check_stats(input string what, input int exp_h, input int exp_m);
        int dh, dm;
        dh = stat_hits   - snap_hits;
        dm = stat_misses - snap_miss;
        checks++;
        if (dh != exp_h || dm != exp_m) begin
            errors++;
            $display("  [FAIL] %-34s hits=%0d (exp %0d)  misses=%0d (exp %0d)",
                     what, dh, exp_h, dm, exp_m);
        end
    endtask

    // ------------------------------------------------------------------
    // CPU bus driver
    //   cpu_req is a single-cycle pulse; wait for the cpu_ready pulse.
    // ------------------------------------------------------------------
    task automatic do_cpu(input  bit                    we,
                          input  logic [ADDR_WIDTH-1:0] addr,
                          input  logic [DATA_WIDTH-1:0] wdata,
                          input  logic [3:0]            be,
                          output logic [DATA_WIDTH-1:0] rdata);
        int guard;
        @(negedge clk);
        cpu_req   = 1'b1;
        cpu_we    = we;
        cpu_addr  = addr;
        cpu_wdata = wdata;
        cpu_be    = be;
        @(negedge clk);
        cpu_req = 1'b0;

        guard = 0;
        while (!cpu_ready) begin
            @(negedge clk);
            guard++;
            if (guard > 2000) begin
                $display("  [FATAL] cpu_ready never asserted for addr 0x%08h", addr);
                $fatal(1, "bus hang");
            end
        end
        rdata = cpu_rdata;
    endtask

    // Cache write, mirrored into the reference model.
    task automatic cw(input logic [ADDR_WIDTH-1:0] addr,
                      input logic [DATA_WIDTH-1:0] data,
                      input logic [3:0]            be);
        logic [DATA_WIDTH-1:0] dummy;
        int unsigned wa;
        do_cpu(1'b1, addr, data, be, dummy);
        wa = addr >> 2;
        for (int b = 0; b < BYTES_PER_WORD; b++)
            if (be[b]) ref_mem[wa][b*8 +: 8] = data[b*8 +: 8];
    endtask

    // Cache read, checked against the reference model.
    task automatic cr(input logic [ADDR_WIDTH-1:0] addr);
        logic [DATA_WIDTH-1:0] got;
        int unsigned wa;
        wa = addr >> 2;
        do_cpu(1'b0, addr, '0, 4'h0, got);
        check32($sformatf("read 0x%08h", addr), got, ref_mem[wa]);
    endtask

    // Peek at main memory without going through the cache.
    function automatic logic [DATA_WIDTH-1:0] mem_peek(input logic [ADDR_WIDTH-1:0] addr);
        return u_mem.mem[addr >> 2];
    endfunction

    // ==================================================================
    //  Tests
    // ==================================================================

    // 1. The associativity proof: NUM_WAYS distinct tags on one index must
    //    all stay resident simultaneously. A direct-mapped cache fails the
    //    second round; an N-way cache hits every time.
    task automatic test_associativity();
        logic [31:0] base;
        base = (NUM_SETS - 3) * BLOCK_BYTES;   // a cold, otherwise-unused index

        $display("\n-- test 1: %0d-way associativity on one index", NUM_WAYS);

        snap();
        for (int t = 0; t < NUM_WAYS; t++)
            cr(base + (t * WAY_STRIDE));
        check_stats("first touch: all compulsory misses", 0, NUM_WAYS);

        snap();
        for (int t = 0; t < NUM_WAYS; t++)
            cr(base + (t * WAY_STRIDE));
        check_stats("all NUM_WAYS lines still resident", NUM_WAYS, 0);

        // One tag too many: the set now thrashes.
        snap();
        for (int t = 0; t <= NUM_WAYS; t++)
            cr(base + (t * WAY_STRIDE));
        if (stat_misses - snap_miss == 0) begin
            errors++;
            $display("  [FAIL] %0d tags on a %0d-way set should have missed",
                     NUM_WAYS + 1, NUM_WAYS);
        end
        checks++;
    endtask

    // 2. Cold miss then hits inside the same block.
    task automatic test_cold_miss_and_hits();
        $display("\n-- test 2: cold miss, then hits within the block");
        snap();
        cr(32'h0000_0000);
        check_stats("cold miss counts as 1 miss", 0, 1);

        snap();
        cr(32'h0000_0004);
        cr(32'h0000_0008);
        cr(32'h0000_000C);
        check_stats("rest of block hits", 3, 0);
    endtask

    // 3. Write hit into an already-resident block.
    task automatic test_write_hit();
        logic [31:0] pre_mem;
        $display("\n-- test 3: write hit");
        pre_mem = mem_peek(32'h0000_0004);
        snap();
        cw(32'h0000_0004, 32'hDEAD_BEEF, 4'hF);
        check_stats("write hit", 1, 0);
        cr(32'h0000_0004);
        // Write-back policy: main memory must NOT have the new value yet.
        check32("memory still stale (write-back)", mem_peek(32'h0000_0004), pre_mem);
    endtask

    // 4. Write miss must allocate the whole block, not just the written word.
    task automatic test_write_miss_allocate();
        $display("\n-- test 4: write miss / write allocate");
        snap();
        cw(32'h0000_0104, 32'hCAFE_BABE, 4'hF);
        check_stats("write miss allocates", 0, 1);

        snap();
        cr(32'h0000_0100);   // never written -> must equal memory contents
        cr(32'h0000_0104);   // the word we wrote
        cr(32'h0000_0108);
        cr(32'h0000_010C);
        check_stats("whole line was fetched", 4, 0);
    endtask

    // 5. Byte-enable merging on write hits.
    task automatic test_byte_enables();
        $display("\n-- test 5: byte enables");
        cw(32'h0000_0200, 32'hAABB_CCDD, 4'b1111);
        cr(32'h0000_0200);
        cw(32'h0000_0200, 32'h1122_3344, 4'b0001);   // -> AABBCC44
        cr(32'h0000_0200);
        cw(32'h0000_0200, 32'h5566_7788, 4'b1100);   // -> 5566CC44
        cr(32'h0000_0200);
        check32("be merge result", ref_mem[32'h200 >> 2], 32'h5566_CC44);
        cw(32'h0000_0200, 32'hFFFF_FFFF, 4'b0110);   // -> 55FFFF44
        cr(32'h0000_0200);
    endtask

    // 6. A dirty line must reach memory before its way is reused.
    task automatic test_dirty_eviction();
        logic [31:0] a;
        logic [31:0] pre_mem;
        $display("\n-- test 6: dirty eviction and write-back");

        a       = 5 * BLOCK_BYTES;     // index 5, tag 0 -- untouched so far
        pre_mem = mem_peek(a);

        cw(a, 32'hFEED_FACE, 4'hF);
        check32("victim not yet written back", mem_peek(a), pre_mem);

        // NUM_WAYS further tags on the same index guarantee this line is out.
        for (int t = 1; t <= NUM_WAYS; t++)
            cr(a + (t * WAY_STRIDE));

        check32("dirty word written back",   mem_peek(a),      32'hFEED_FACE);
        check32("clean word 1 written back", mem_peek(a + 4),  ref_mem[(a+4)  >> 2]);
        check32("clean word 2 written back", mem_peek(a + 8),  ref_mem[(a+8)  >> 2]);
        check32("clean word 3 written back", mem_peek(a + 12), ref_mem[(a+12) >> 2]);

        snap();
        cr(a);                          // must come back from memory
        check_stats("re-fetch after eviction", 0, 1);
    endtask

    // 7. Hammer one index with NUM_WAYS+1 competing tags.
    task automatic test_conflict_thrash();
        logic [31:0] addr;
        $display("\n-- test 7: %0d-tag conflict thrash on one index", NUM_WAYS + 1);
        for (int k = 0; k < 40; k++) begin
            for (int t = 0; t <= NUM_WAYS; t++) begin
                addr = (t * WAY_STRIDE) + 32'h0000_0800 + ((k % BLOCK_WORDS) * 4);
                cw(addr, 32'hA000_0000 | (k << 8) | t, 4'hF);
                cr(addr);
            end
        end
    endtask

    // 8. Multi-stream benchmark -- the workload associativity actually fixes.
    //    (Runs before the random phase; see the main sequence below.)
    //
    //    Three sequential streams placed exactly CACHE_BYTES apart, walked in
    //    lockstep (the classic "C[i] = A[i] + B[i]" access pattern). Because
    //    the separation is one full capacity, the three streams collide on the
    //    same index in *every* configuration, no matter how NUM_SETS changes.
    //
    //      1-way / 2-way : fewer ways than streams -> every access thrashes
    //      4-way / 8-way : all three lines coexist -> only compulsory misses,
    //                      so 3 of every 4 words hit (75%)
    //
    //    Read-only, so nothing here is perturbed by writeback traffic.
    task automatic test_stream_benchmark(input int n_words);
        $display("\n-- test 8: 3-stream benchmark, streams 0x%04h apart", CACHE_BYTES);
        for (int i = 0; i < n_words; i++) begin
            cr((0 * CACHE_BYTES) + (i * 4));
            cr((1 * CACHE_BYTES) + (i * 4));
            cr((2 * CACHE_BYTES) + (i * 4));
        end
    endtask

    // 9. Constrained-random traffic.
    task automatic test_random(input int n_ops);
        logic [31:0] addr;
        logic [31:0] data;
        logic [3:0]  be;
        $display("\n-- test 9: %0d random operations", n_ops);
        for (int i = 0; i < n_ops; i++) begin
            addr = $urandom_range(0, TEST_WORDS - 1) << 2;
            if ($urandom_range(0, 99) < 40) begin
                data = $urandom();
                be   = $urandom_range(1, 15);
                cw(addr, data, be);
            end else begin
                cr(addr);
            end
        end
    endtask

    // 9. Force every way of every set out, then compare all of memory.
    task automatic test_drain_and_compare();
        int mismatches;
        $display("\n-- test 10: drain every way, then full memory compare");

        for (int p = 0; p < FLUSH_PASSES; p++)
            for (int i = 0; i < NUM_SETS; i++)
                cr(FLUSH_BASE + (p * WAY_STRIDE) + (i * BLOCK_BYTES));

        mismatches = 0;
        for (int w = 0; w < TEST_WORDS; w++) begin
            if (u_mem.mem[w] !== ref_mem[w]) begin
                if (mismatches < 10)
                    $display("  [FAIL] memory word 0x%04h: got=0x%08h exp=0x%08h",
                             w, u_mem.mem[w], ref_mem[w]);
                mismatches++;
            end
        end
        checks++;
        if (mismatches != 0) begin
            errors++;
            $display("  [FAIL] %0d/%0d memory words differ after drain",
                     mismatches, TEST_WORDS);
        end else begin
            $display("   all %0d test-region words match the reference model",
                     TEST_WORDS);
        end
    endtask

    // ==================================================================
    //  Main
    // ==================================================================
    initial begin
        logic [31:0] pat;
        logic [31:0] wv;
        real         h_r, m_r, rate;

        cpu_req   = 1'b0;
        cpu_we    = 1'b0;
        cpu_addr  = '0;
        cpu_wdata = '0;
        cpu_be    = '0;

        // Deterministic backing-store pattern, mirrored into the golden model.
        for (int w = 0; w < MEM_WORDS; w++) begin
            wv           = w;
            pat          = {~wv[15:0], wv[15:0]};
            u_mem.mem[w] = pat;
            ref_mem[w]   = pat;
        end

        $display("========================================================");
        $display(" Cache controller testbench");
        $display("   organization : %0d sets x %0d ways = %0d lines",
                 NUM_SETS, NUM_WAYS, TOTAL_LINES);
        $display("   capacity     : %0d B (%0d B blocks)", CACHE_BYTES, BLOCK_BYTES);
        $display("   way stride   : 0x%04h", WAY_STRIDE);
        $display("   memory       : %0d B", MEM_WORDS * BYTES_PER_WORD);
        $display("========================================================");

        rst_n = 1'b0;
        repeat (5) @(negedge clk);
        rst_n = 1'b1;
        repeat (2) @(negedge clk);

        test_associativity();
        test_cold_miss_and_hits();
        test_write_hit();
        test_write_miss_allocate();
        test_byte_enables();
        test_dirty_eviction();
        test_conflict_thrash();

        bench_h = stat_hits;
        bench_m = stat_misses;
        test_stream_benchmark(1024);
        bench_h = stat_hits   - bench_h;
        bench_m = stat_misses - bench_m;

        rand_h = stat_hits;
        rand_m = stat_misses;
        test_random(3000);
        rand_h = stat_hits   - rand_h;
        rand_m = stat_misses - rand_m;

        test_drain_and_compare();

        h_r  = stat_hits;
        m_r  = stat_misses;
        rate = (h_r + m_r) > 0.0 ? (100.0 * h_r / (h_r + m_r)) : 0.0;

        $display("\n========================================================");
        $display(" config     : %0d-way, %0d sets", NUM_WAYS, NUM_SETS);
        $display(" checks run : %0d", checks);
        $display(" hits       : %0d", stat_hits);
        $display(" misses     : %0d", stat_misses);
        $display(" writebacks : %0d", stat_writebacks);
        $display(" hit rate   : %0.2f %%", rate);
        h_r = rand_h;
        m_r = rand_m;
        $display(" SWEEP %0d-way RANDOM | hits %0d misses %0d | hit rate %0.2f %%",
                 NUM_WAYS, rand_h, rand_m,
                 (h_r + m_r) > 0.0 ? (100.0 * h_r / (h_r + m_r)) : 0.0);
        h_r = bench_h;
        m_r = bench_m;
        $display(" SWEEP %0d-way STREAM | hits %0d misses %0d | hit rate %0.2f %%",
                 NUM_WAYS, bench_h, bench_m,
                 (h_r + m_r) > 0.0 ? (100.0 * h_r / (h_r + m_r)) : 0.0);
        if (errors == 0)
            $display(" RESULT     : *** PASS ***");
        else
            $display(" RESULT     : *** FAIL (%0d errors) ***", errors);
        $display("========================================================\n");

        if (errors != 0) $fatal(1, "testbench failed");
        $finish;
    end

    // Global watchdog (ns, timescale 1ns).
    initial begin
        #50_000_000;
        $display("*** TIMEOUT ***");
        $fatal(1, "simulation timeout");
    end

`ifdef VCD
    initial begin
        $dumpfile("cache.vcd");
        $dumpvars(0, tb_cache_controller);
    end
`endif

endmodule
