`timescale 1ns/1ps
// Every 12-cycle enable mask, followed by a possible final second half
// and exactly two drain clocks. Predict from accepted sends, never DUT state.
module stalls;
    reg clk=0,rst_n=0,en=0;
    always #5 clk=!clk;
    wire hb_tx,rx_bit,rx_valid,rx_viol,locked;
    wire [31:0] err_cnt,bit_cnt,viol_cnt,tx_bit_cnt;
    wire hb_rx=hb_tx;
    link_top dut(.*);
    localparam [0:5] WORDS=6'b000010;
    integer mask,t,halves,got,issued=0,received=0;
    reg expect_valid,line,first;
    initial begin
        for (mask=0;mask<4096;mask=mask+1) begin
            @(negedge clk); rst_n=0; en=0;
            halves=0;got=0;line=0;
            for (t=0;t<15;t=t+1) begin
                @(negedge clk); rst_n=1;
                en=t<12 ? mask[t] : (t==12 && halves[0]);
                // A completed pair at the transmitter is seen on this edge.
                expect_valid=(halves/2)>got;
                if (en) begin
                    first=!halves[0];
                    line=first ? WORDS[halves/2] : !WORDS[halves/2];
                    halves=halves+1;
                    issued=issued+1;
                end
                @(posedge clk); #1;
                if (hb_tx!==line || rx_valid!==expect_valid || tx_bit_cnt!==((halves+1)/2) ||
                    {rx_viol,viol_cnt,locked,bit_cnt,err_cnt}!==0)
                    $fatal(1,"Unexpected status mask=%h t=%0d",mask,t);
                if (expect_valid) begin
                    if (rx_bit!==WORDS[got]) $fatal(1,"Incorrect bit mask=%h t=%0d",mask,t);
                    got=got+1;
                    received=received+1;
                end
            end
            if (got*2!=halves || rx_valid) $fatal(1,"Not drained mask=%h",mask);
        end
        if (issued!=26624 || received!=13312) $fatal(1,"Missing transactions");
        $display("STALLS PASS masks=%0d clocks=%0d halves=%0d delivered=%0d",mask,15*mask,issued,received);
        $finish;
    end
    initial #800000 $fatal(1,"Timeout");
endmodule
