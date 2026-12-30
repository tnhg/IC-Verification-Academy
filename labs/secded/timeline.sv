module timeline;
    timeunit 1ns;
    timeprecision 1ps;
    reg clk=0, rst_n=0, we=0, re=0, inj=0;
    reg [38:0] mask=0;
    localparam [31:0] DATA=32'ha5a51234;
    wire [31:0] q;
    wire valid,corr,unc;
    always #5 clk=~clk;

    secded_sram #(.ADDR_W(4),.FAULT_INJECTION(1)) dut(
        .clk(clk),.rst_n(rst_n),
        .wr_en(we),.wr_addr(4'd3),.wr_data(DATA),
        .rd_en(re),.rd_addr(4'd3),.rd_data(q),.rd_valid(valid),
        .rd_corrected(corr),.rd_uncorrectable(unc),
        .inject_en(inj),.inject_addr(4'd3),.inject_mask(mask));

    integer tick=0;
    reg [31:0] stored,expected;
    reg [38:0] damage;
    reg wanted_corr,wanted_unc;
    task automatic step(input string op, input [38:0] delta);
        integer flips;
        begin
            @(negedge clk);
            rst_n=(op!="reset");
            we=(op=="write");
            re=(op=="read");
            inj=(op=="flip");
            mask=delta;
            // This model tracks injected positions directly. It never decodes an RTL syndrome.
            if (we) begin stored=DATA; damage=0; end
            if (inj) damage=damage^delta;
            if (!rst_n) begin
                expected=0; wanted_corr=0; wanted_unc=0;
                #1;
                if ({valid,q,corr,unc}!==35'd0) $fatal(1,"ASYNC_RESET");
            end
            if (re) begin
                flips=$countones(damage);
                if (flips>2) $fatal(1,"Illegal stimulus");
                expected=stored ^ ((flips==2) ? damage[31:0] : 32'd0);
                wanted_corr=(flips==1);
                wanted_unc=(flips==2);
            end
            @(posedge clk); #1;
            // Only the teaching trace taps storage. Verdicts below use external pins.
            $display("TRACE tick=%0d ns=%0d op=%s mask=%010x raw=%010x valid=%b data=%08x corr=%b unc=%b want=%08x wc=%b wu=%b",
                tick,$time,op,mask,dut.memory[3],valid,q,corr,unc,expected,wanted_corr,wanted_unc);
            if (valid!==re || q!==expected || unc!==wanted_unc)
                $fatal(1,"READ tick=%0d",tick);
            if (corr!==wanted_corr)
                $fatal(1,"CORRECTED tick=%0d data=%08x got=%b expected=%b",tick,q,corr,wanted_corr);
            tick=tick+1;
        end
    endtask

    initial begin
        step("reset",0);
        step("write",0);
        step("read",0);                  // Clean baseline
        step("flip",39'h1);              // Data bit 0
        step("read",0);
        step("read",0);                  // Corrected twice, no write-back
        step("flip",39'h2);              // Accumulate data bit 1
        step("read",0);                  // Two bits, detected but not corrected
        step("write",0);
        step("flip",39'h0100000000);     // Hamming check bit 0
        step("read",0);
        step("write",0);
        step("flip",39'h4000000000);     // Overall parity only
        step("read",0);
        step("read",0);
        step("reset",0);                 // Clears output state, leaves storage intact
        step("read",0);
        step("write",0);
        step("read",0);
        step("idle",0);
        $display("TIMELINE PASS steps=%0d",tick);
        $finish;
    end
    initial begin #1000; $fatal(1,"Timeline timeout"); end
endmodule
