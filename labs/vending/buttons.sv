`timescale 1ns/1ps
`default_nettype none
// Accept a new physical level after 1 + 2^WIDTH equal samples, then align
// the stable level through two synchronization stages. No access to DUT state.
module buttons #(parameter WIDTH=2);
    reg clk=0, rst_n=0, btn_in=0;
    wire debounced,btn_pulse;
    debouncer #(.CNT_WIDTH(WIDTH)) dut(.*);
    reg filtered,d1,d2,latest,old;
    integer mask,k,run,clocks=0,pulses=0;
    always #5 clk=!clk;
    initial begin
        for(mask=0;mask<4096;mask=mask+1) begin
            @(negedge clk);
            rst_n=0;
            btn_in=0;
            run=0;latest=0;filtered=0;d1=0;d2=0;old=0;
            @(posedge clk); #1;
            if ({debounced,btn_pulse}!==0) $fatal(1,"Reset");
            for(k=0;k<15+(1<<WIDTH);k=k+1) begin
                @(negedge clk);
                rst_n=1;
                btn_in=(k<12) ? mask[k] : 1'b0;
                run=btn_in==latest ? run+1 : 1;
                latest=btn_in;
                old=d2;
                d2=d1;
                d1=filtered;
                if(run>=(1<<WIDTH)+1) filtered=latest;
                @(posedge clk); #1;
                if(debounced!==d2 || btn_pulse!==(d2 && !old))
                    $fatal(1,"Bad filter mask=%03h step=%0d",mask,k);
                pulses=pulses+btn_pulse;
                clocks=clocks+1;
            end
            if (debounced!==0) $fatal(1,"Not drained");
        end
        $display("BUTTONS PASS width=%0d masks=4096 clocks=%0d pulses=%0d",WIDTH,clocks,pulses);
        $finish;
    end
    initial #1500000 $fatal(1,"Timeout");
endmodule
`default_nettype wire
