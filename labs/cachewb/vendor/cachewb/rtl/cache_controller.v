// ============================================================================
//  cache_controller.v
//
//  N-way set-associative, write-back, write-allocate data cache controller
//  with tree-PLRU replacement.
//
//  Verilog-2001, synthesizable, no vendor primitives.
//
//  NUM_WAYS selects the organization:
//      1  -> direct-mapped (replacement logic degenerates away)
//      2  -> 2-way, 1 PLRU bit per set
//      4  -> 4-way, 3 PLRU bits per set
//      8  -> 8-way, 7 PLRU bits per set
//
//  Address decomposition (defaults: 32-bit addr, 32-bit word, 4 words/block,
//  64 sets, 4 ways -> 4 KB cache):
//
//      31                10 9         4 3   2 1     0
//     +--------------------+-----------+-----+-------+
//     |        TAG (22)    | INDEX (6) |WOFF | BOFF  |
//     +--------------------+-----------+-----+-------+
//
//  CPU protocol
//  ------------
//    cpu_req    : single-cycle pulse. Latches addr/we/wdata/be.
//                 Do NOT issue a new request while one is outstanding.
//    cpu_ready  : single-cycle pulse, marks completion.
//                 On a read, cpu_rdata is valid during that same cycle.
//
//  Memory protocol (block burst, one word per transfer)
//  ---------------------------------------------------
//    Controller raises mem_req with mem_we / mem_addr (block base address)
//    and holds them for the whole burst. Memory replies with exactly
//    BLOCK_WORDS mem_ack pulses; words move in ascending order, word 0 first.
//      read  : memory drives mem_rdata on every cycle mem_ack is high
//      write : memory captures mem_wdata on every cycle mem_ack is high
//    Controller drops mem_req on the last ack and leaves it low for at least
//    one cycle before starting the next burst.
//
//  Parameter constraints:
//    BLOCK_WORDS, NUM_SETS : powers of two >= 2
//    NUM_WAYS              : 1, 2, 4 or 8
// ============================================================================

`timescale 1ns / 1ps
`default_nettype none

module cache_controller #(
    parameter ADDR_WIDTH  = 32,
    parameter DATA_WIDTH  = 32,
    parameter BLOCK_WORDS = 4,
    parameter NUM_SETS    = 64,
    parameter NUM_WAYS    = 4
) (
    input  wire                      clk,
    input  wire                      rst_n,

    // ---------------- CPU side ----------------
    input  wire                      cpu_req,
    input  wire                      cpu_we,
    input  wire [ADDR_WIDTH-1:0]     cpu_addr,
    input  wire [DATA_WIDTH-1:0]     cpu_wdata,
    input  wire [DATA_WIDTH/8-1:0]   cpu_be,
    output reg  [DATA_WIDTH-1:0]     cpu_rdata,
    output reg                       cpu_ready,

    // ---------------- Memory side -------------
    output reg                       mem_req,
    output reg                       mem_we,
    output reg  [ADDR_WIDTH-1:0]     mem_addr,
    output wire [DATA_WIDTH-1:0]     mem_wdata,
    input  wire [DATA_WIDTH-1:0]     mem_rdata,
    input  wire                      mem_ack,

    // ---------------- Statistics --------------
    output reg  [31:0]               stat_hits,
    output reg  [31:0]               stat_misses,
    output reg  [31:0]               stat_writebacks
);

    // ------------------------------------------------------------------
    // Derived geometry
    // ------------------------------------------------------------------
    function integer clog2;
        input integer value;
        integer v;
        begin
            v = value - 1;
            for (clog2 = 0; v > 0; clog2 = clog2 + 1)
                v = v >> 1;
        end
    endfunction

    localparam BYTES_PER_WORD = DATA_WIDTH / 8;
    localparam BOFF_W         = clog2(BYTES_PER_WORD);
    localparam WOFF_W         = clog2(BLOCK_WORDS);
    localparam INDEX_W        = clog2(NUM_SETS);
    localparam TAG_W          = ADDR_WIDTH - INDEX_W - WOFF_W - BOFF_W;
    localparam BLK_ALIGN_W    = WOFF_W + BOFF_W;

    // Replacement-tree geometry. NUM_WAYS == 1 collapses the tree to nothing,
    // but widths must stay >= 1 bit to remain legal Verilog.
    localparam TREE_LEVELS  = (NUM_WAYS <= 1) ? 0 : clog2(NUM_WAYS);
    localparam WAY_W        = (TREE_LEVELS < 1) ? 1 : TREE_LEVELS;
    localparam WAY_SLOTS    = 1 << WAY_W;
    localparam PLRU_PER_SET = (NUM_WAYS <= 1) ? 1 : NUM_WAYS - 1;

    localparam TAG_DEPTH    = WAY_SLOTS * NUM_SETS;
    localparam DATA_DEPTH   = TAG_DEPTH * BLOCK_WORDS;
    localparam TAG_ADDR_W   = WAY_W + INDEX_W;
    localparam DATA_ADDR_W  = TAG_ADDR_W + WOFF_W;
    localparam SET_WORDS    = NUM_SETS * BLOCK_WORDS;

    // ------------------------------------------------------------------
    // FSM encoding
    // ------------------------------------------------------------------
    localparam [2:0] S_IDLE      = 3'd0,   // wait for a CPU request
                     S_TAG_CHECK = 3'd1,   // compare all ways, hit or start miss
                     S_WRITEBACK = 3'd2,   // burst the dirty victim out
                     S_ALLOC_REQ = 3'd3,   // one dead cycle, then launch refill
                     S_ALLOCATE  = 3'd4;   // burst the new block in

    reg [2:0] state;

    // ------------------------------------------------------------------
    // Latched CPU request
    // ------------------------------------------------------------------
    reg [ADDR_WIDTH-1:0]     req_addr;
    reg                      req_we;
    reg [DATA_WIDTH-1:0]     req_wdata;
    reg [BYTES_PER_WORD-1:0] req_be;

    wire [TAG_W-1:0]   req_tag   = req_addr[ADDR_WIDTH-1 -: TAG_W];
    wire [INDEX_W-1:0] req_index = req_addr[BLK_ALIGN_W +: INDEX_W];
    wire [WOFF_W-1:0]  req_woff  = req_addr[BOFF_W      +: WOFF_W];

    // Marks the tag-check that replays a refilled request, so one miss is not
    // also counted as a hit.
    reg retry;

    // ------------------------------------------------------------------
    // Storage
    //   tag / data  : combinational read -> LUTRAM or registers
    //   valid/dirty : flat flop vectors so reset clears them in one cycle
    //   plru        : PLRU_PER_SET bits per set, tree-encoded
    // ------------------------------------------------------------------
    reg [TAG_W-1:0]      tag_ram  [0:TAG_DEPTH-1];
    reg [DATA_WIDTH-1:0] data_ram [0:DATA_DEPTH-1];
    reg [TAG_DEPTH-1:0]  valid_bits;
    reg [TAG_DEPTH-1:0]  dirty_bits;
    reg [NUM_SETS*PLRU_PER_SET-1:0] plru_bits;

    // ------------------------------------------------------------------
    // Parallel tag compare across all ways
    // ------------------------------------------------------------------
    reg [NUM_WAYS-1:0] way_hit;
    integer            hw;
    always @(*) begin
        for (hw = 0; hw < NUM_WAYS; hw = hw + 1)
            way_hit[hw] = valid_bits[hw*NUM_SETS + req_index] &&
                          (tag_ram[hw*NUM_SETS + req_index] == req_tag);
    end

    wire hit = |way_hit;

    // Hit-way encoder (one-hot -> binary).
    reg [WAY_W-1:0] hit_way;
    integer         ew;
    always @(*) begin
        hit_way = {WAY_W{1'b0}};
        for (ew = 0; ew < NUM_WAYS; ew = ew + 1)
            if (way_hit[ew]) hit_way = ew[WAY_W-1:0];
    end

    // ------------------------------------------------------------------
    // Replacement: prefer an invalid way, otherwise walk the PLRU tree
    // ------------------------------------------------------------------
    wire [PLRU_PER_SET-1:0] plru_cur =
             plru_bits[req_index*PLRU_PER_SET +: PLRU_PER_SET];

    // Lowest-numbered invalid way, if any.
    reg             have_invalid;
    reg [WAY_W-1:0] invalid_way;
    integer         iw;
    always @(*) begin
        have_invalid = 1'b0;
        invalid_way  = {WAY_W{1'b0}};
        for (iw = NUM_WAYS-1; iw >= 0; iw = iw - 1)
            if (!valid_bits[iw*NUM_SETS + req_index]) begin
                have_invalid = 1'b1;
                invalid_way  = iw[WAY_W-1:0];
            end
    end

    // Tree walk: at each node the bit says which subtree to evict from.
    reg [WAY_W-1:0] plru_way;
    integer         pv_node, pv_lvl;
    reg             pv_bit;
    always @(*) begin
        plru_way = {WAY_W{1'b0}};
        pv_node  = 0;
        for (pv_lvl = 0; pv_lvl < TREE_LEVELS; pv_lvl = pv_lvl + 1) begin
            pv_bit   = plru_cur[pv_node];
            plru_way = (plru_way << 1) | pv_bit;
            pv_node  = 2*pv_node + 1 + (pv_bit ? 1 : 0);
        end
    end

    wire [WAY_W-1:0] victim_way_c = have_invalid ? invalid_way : plru_way;

    // Victim metadata, read from the way we are about to evict.
    wire [TAG_ADDR_W-1:0] victim_addr  = victim_way_c*NUM_SETS + req_index;
    wire [TAG_W-1:0]      victim_tag   = tag_ram[victim_addr];
    wire                  victim_valid = valid_bits[victim_addr];
    wire                  victim_dirty = dirty_bits[victim_addr];

    // Tree update: point every node on the accessed way's path *away* from it.
    reg [PLRU_PER_SET-1:0] plru_upd;
    integer                pu_node, pu_lvl;
    reg                    pu_bit;
    always @(*) begin
        plru_upd = plru_cur;
        pu_node  = 0;
        for (pu_lvl = 0; pu_lvl < TREE_LEVELS; pu_lvl = pu_lvl + 1) begin
            pu_bit            = hit_way[TREE_LEVELS-1-pu_lvl];
            plru_upd[pu_node] = ~pu_bit;
            pu_node           = 2*pu_node + 1 + (pu_bit ? 1 : 0);
        end
    end

    // ------------------------------------------------------------------
    // Shared array port
    //   tag check      -> the hit way, the requested word
    //   writeback/fill -> the victim way, the burst word
    // ------------------------------------------------------------------
    reg  [WOFF_W-1:0] burst_cnt;
    reg  [WAY_W-1:0]  victim_way;      // latched at the miss decision

    wire [WAY_W-1:0]  way_sel  = (state == S_TAG_CHECK) ? hit_way  : victim_way;
    wire [WOFF_W-1:0] woff_sel = (state == S_TAG_CHECK) ? req_woff : burst_cnt;

    wire [TAG_ADDR_W-1:0]  tag_addr  = way_sel*NUM_SETS + req_index;
    wire [DATA_ADDR_W-1:0] data_addr = way_sel*SET_WORDS +
                                       req_index*BLOCK_WORDS + woff_sel;

    wire [DATA_WIDTH-1:0] data_rd = data_ram[data_addr];

    assign mem_wdata = data_rd;   // only meaningful while mem_we is high

    // ------------------------------------------------------------------
    // Byte-enable merge
    // ------------------------------------------------------------------
    function [DATA_WIDTH-1:0] merge_bytes;
        input [DATA_WIDTH-1:0]     old_word;
        input [DATA_WIDTH-1:0]     new_word;
        input [BYTES_PER_WORD-1:0] be;
        integer b;
        begin
            merge_bytes = old_word;
            for (b = 0; b < BYTES_PER_WORD; b = b + 1)
                if (be[b]) merge_bytes[b*8 +: 8] = new_word[b*8 +: 8];
        end
    endfunction

    // ------------------------------------------------------------------
    // Main FSM
    // ------------------------------------------------------------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state           <= S_IDLE;
            valid_bits      <= {TAG_DEPTH{1'b0}};
            dirty_bits      <= {TAG_DEPTH{1'b0}};
            plru_bits       <= {(NUM_SETS*PLRU_PER_SET){1'b0}};
            burst_cnt       <= {WOFF_W{1'b0}};
            victim_way      <= {WAY_W{1'b0}};
            retry           <= 1'b0;
            cpu_ready       <= 1'b0;
            cpu_rdata       <= {DATA_WIDTH{1'b0}};
            mem_req         <= 1'b0;
            mem_we          <= 1'b0;
            mem_addr        <= {ADDR_WIDTH{1'b0}};
            req_addr        <= {ADDR_WIDTH{1'b0}};
            req_we          <= 1'b0;
            req_wdata       <= {DATA_WIDTH{1'b0}};
            req_be          <= {BYTES_PER_WORD{1'b0}};
            stat_hits       <= 32'd0;
            stat_misses     <= 32'd0;
            stat_writebacks <= 32'd0;
        end else begin
            cpu_ready <= 1'b0;          // ready is a one-cycle pulse

            case (state)

            // ----------------------------------------------------------
            S_IDLE: begin
                if (cpu_req) begin
                    req_addr  <= cpu_addr;
                    req_we    <= cpu_we;
                    req_wdata <= cpu_wdata;
                    req_be    <= cpu_be;
                    retry     <= 1'b0;
                    state     <= S_TAG_CHECK;
                end
            end

            // ----------------------------------------------------------
            S_TAG_CHECK: begin
                if (hit) begin
                    if (!retry) stat_hits <= stat_hits + 32'd1;
                    retry <= 1'b0;

                    if (req_we) begin
                        data_ram[data_addr] <= merge_bytes(data_rd, req_wdata, req_be);
                        dirty_bits[tag_addr] <= 1'b1;
                    end else begin
                        cpu_rdata <= data_rd;
                    end

                    // Mark the accessed way as most-recently-used.
                    plru_bits[req_index*PLRU_PER_SET +: PLRU_PER_SET] <= plru_upd;

                    cpu_ready <= 1'b1;
                    state     <= S_IDLE;
                end else begin
                    stat_misses <= stat_misses + 32'd1;
                    retry       <= 1'b1;
                    burst_cnt   <= {WOFF_W{1'b0}};
                    victim_way  <= victim_way_c;

                    if (victim_valid && victim_dirty) begin
                        stat_writebacks <= stat_writebacks + 32'd1;
                        mem_req  <= 1'b1;
                        mem_we   <= 1'b1;
                        mem_addr <= {victim_tag, req_index, {BLK_ALIGN_W{1'b0}}};
                        state    <= S_WRITEBACK;
                    end else begin
                        state    <= S_ALLOC_REQ;
                    end
                end
            end

            // ----------------------------------------------------------
            S_WRITEBACK: begin
                if (mem_ack) begin
                    if (burst_cnt == (BLOCK_WORDS - 1)) begin
                        dirty_bits[tag_addr] <= 1'b0;
                        mem_req <= 1'b0;      // idle cycle between bursts
                        mem_we  <= 1'b0;
                        state   <= S_ALLOC_REQ;
                    end else begin
                        burst_cnt <= burst_cnt + 1'b1;
                    end
                end
            end

            // ----------------------------------------------------------
            S_ALLOC_REQ: begin
                mem_req   <= 1'b1;
                mem_we    <= 1'b0;
                mem_addr  <= {req_tag, req_index, {BLK_ALIGN_W{1'b0}}};
                burst_cnt <= {WOFF_W{1'b0}};
                state     <= S_ALLOCATE;
            end

            // ----------------------------------------------------------
            S_ALLOCATE: begin
                if (mem_ack) begin
                    data_ram[data_addr] <= mem_rdata;
                    if (burst_cnt == (BLOCK_WORDS - 1)) begin
                        mem_req              <= 1'b0;
                        tag_ram[tag_addr]    <= req_tag;
                        valid_bits[tag_addr] <= 1'b1;
                        dirty_bits[tag_addr] <= 1'b0;
                        state                <= S_TAG_CHECK;  // replay: now hits
                    end else begin
                        burst_cnt <= burst_cnt + 1'b1;
                    end
                end
            end

            // ----------------------------------------------------------
            default: state <= S_IDLE;

            endcase
        end
    end

`ifdef CACHE_ASSERT
    // Simulation-only sanity checks (not synthesized).
    always @(posedge clk) begin
        if (rst_n && cpu_req && state != S_IDLE)
            $display("[%0t] cache_controller ERROR: cpu_req while busy (state=%0d)",
                     $time, state);
        if (rst_n && state == S_TAG_CHECK && (way_hit & (way_hit - 1)) != 0)
            $display("[%0t] cache_controller ERROR: multiple ways hit (%b)",
                     $time, way_hit);
    end
`endif

endmodule

`default_nettype wire
