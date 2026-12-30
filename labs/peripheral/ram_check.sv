`timescale 1ns/1ps
// Independent port-level model. No hierarchical read of DUT storage.
module ram_check #(parameter AW = 3, DW = 8);
    localparam N = 1 << AW;
    logic clk = 0, en = 0;
    logic [AW-1:0] wa = 0, ra = 0;
    logic [DW-1:0] wd = 0, rd;
    logic [DW-1:0] model [0:N-1];
    simple_dual_port_ram #(.ADDR_WIDTH(AW), .DATA_WIDTH(DW)) dut (
        .clk(clk), .write_en(en), .write_address(wa), .write_data(wd),
        .read_address(ra), .read_data(rd)
    );
    // A 50 ns half-cycle leaves enough time to probe 16 words between edges.
    always #50 clk = ~clk;

    integer w, r, mode, pairs = 0, probes = 0;
    logic [DW-1:0] before_edge;

    task automatic compare_read;
        begin
            if (rd !== model[ra])
                $fatal(1, "READ_MISMATCH pair=%0d en=%b wa=%0d ra=%0d expected=%h got=%h",
                       pairs, en, wa, ra, model[ra], rd);
        end
    endtask

    // Scan the entire memory within one half-cycle.
    task automatic scan(input logic level);
        integer i;
        begin
            for (i = 0; i < N; i = i + 1) begin
                ra = i;
                #1;
                if (clk !== level) $fatal(1, "Scan crossed a clock edge");
                compare_read();
                probes = probes + 1;
            end
        end
    endtask

    initial begin
        // Start with a known word at address 0. Every subsequent write must
        // leave it intact. Never assume that power-up contents are zero.
        for (w = 0; w < N; w = w + 1) begin
            @(negedge clk);
            en = 1;
            wa = w;
            wd = 13'h15a0 + w;
            ra = 0;
            #1;
            if (w != 0) compare_read();
            @(posedge clk);
            #1;
            model[w] = wd;
            $display("INIT wa=%0d wd=%h ra=0 expected=%h got=%h", w, wd, model[0], rd);
            if (rd !== model[0])
                $fatal(1, "INIT_MISMATCH wa=%0d ra=0 expected=%h got=%h", w, model[0], rd);
        end
        @(negedge clk);
        en = 0;
        scan(0);

        // All enable x write address x read address combinations. Try to
        // invert every bit, so a lost write cannot hide behind equal data.
        for (mode = 0; mode <= 1; mode = mode + 1)
            for (w = 0; w < N; w = w + 1)
                for (r = 0; r < N; r = r + 1) begin
                    @(negedge clk);
                    en = mode;
                    wa = w;
                    wd = ~model[w];
                    ra = r;
                    #1;
                    compare_read();
                    before_edge = rd;
                    @(posedge clk);
                    #1;
                    if (en) model[w] = wd;
                    compare_read();
                    if (w == 0 && r < 2)
                        $display("EDGE en=%b wa=%0d ra=%0d wd=%h before=%h after=%h",
                                 en, wa, ra, wd, before_edge, rd);
                    // Verify both the target and every untouched word.
                    scan(1);
                    pairs = pairs + 1;
                end
        @(negedge clk);
        en = 0;
        scan(0);
        $display("PASS RAM words=%0d bits=%0d combinations=%0d disabled=%0d same=%0d other=%0d scan_reads=%0d",
                 N, DW, pairs, N*N, N, N*(N-1), probes);
        $finish;
    end
endmodule
