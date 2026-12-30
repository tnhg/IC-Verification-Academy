`timescale 1ns/1ps
// Loopback with a deliberate pause between the first two half-bits.
// tick is one rising edge. Inputs change only on falling edges.
module timeline;
    reg clk=0, rst_n=0, en=0;
    always #5 clk=!clk;
    wire hb_tx,rx_bit,rx_valid,rx_viol,locked;
    wire [31:0] err_cnt,bit_cnt,viol_cnt,tx_bit_cnt;
    wire hb_rx=hb_tx;
    link_top dut (.*);
    localparam [0:11] PAYLOAD=12'b000010001100;
    integer tick,received=0;
    initial begin
        for (tick=0;tick<30;tick=tick+1) begin
            @(negedge clk);
            rst_n=tick>0;
            en=tick==2 || (tick>=5 && tick<=27);
            @(posedge clk);
            $display("TRACE tick=%0d rst_n=%b en=%b delayed=%b dec=%b wire=%b slot=%b",
                tick,rst_n,en,dut.en_d,dut.u_dec.en,hb_rx,dut.u_dec.ph);
            #1;
            $display("AFTER tick=%0d tx=%b next_slot=%b valid=%b bit=%b viol=%b sent=%0d locked=%b checked=%0d errors=%0d illegal=%0d",
                tick,hb_tx,dut.u_dec.ph,rx_valid,rx_bit,rx_viol,tx_bit_cnt,locked,bit_cnt,err_cnt,viol_cnt);
            if (rx_valid!==(tick>=6 && tick<=28 && (tick%2)==0))
                $fatal(1,"VALID_MISMATCH tick=%0d expected=%0d actual=%b illegal_pair=%b",
                    tick,tick>=6 && tick<=28 && (tick%2)==0,rx_valid,rx_viol);
            if (rx_valid) begin
                if (received>=12 || rx_bit!==PAYLOAD[received]) $fatal(1,"Wrong bit tick=%0d",tick);
                received=received+1;
            end
            if ({rx_viol,err_cnt,viol_cnt}!==0 || locked!==(tick>=23))
                $fatal(1,"Unexpected link status tick=%0d",tick);
        end
        if (received!=12 || tx_bit_cnt!==12 || bit_cnt!==3) $fatal(1,"Incomplete drain");
        $display("TIMELINE PASS ticks=30 sent=%0d received=%0d checked=%0d",tx_bit_cnt,received,bit_cnt);
        $finish;
    end
    initial #1000 $fatal(1,"Timeout");
endmodule
