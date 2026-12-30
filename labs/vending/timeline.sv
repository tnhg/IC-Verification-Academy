`timescale 1ns/1ps
`default_nettype none
// A four-clock disturbance followed by a real 50 coin and confirmation.
// TRACE is sampled before NBA updates. AFTER follows the same edge by 1 ns.
module timeline;
    reg clk=0, rst_n=0;
    reg btn_1=0,btn_5=0,btn_10=0,btn_50=0,btn_confirm=0;
    reg [3:0] product_sel=0;
    wire [15:0] inserted_amount, price, change_total;
    wire [15:0] coin_out_50,coin_out_10,coin_out_5,coin_out_1;
    wire [7:0] stock;
    wire [3:0] sel_addr,dispensed_product;
    wire dispense,out_of_stock,insufficient_funds,change_valid;
    wire [19:0] bcd_inserted,bcd_change;
    vending_machine_top #(.DEBOUNCE_WIDTH(2)) dut (.*);
    always #5 clk=!clk;
    integer tick;
    initial begin
        for(tick=0;tick<26;tick=tick+1) begin
            @(negedge clk);
            rst_n=tick>0;
            btn_1=(tick>=1 && tick<=4);
            btn_50=(tick>=5 && tick<=11);
            btn_confirm=(tick>=13 && tick<=19);
            @(posedge clk);
            $display("TRACE tick=%0d rst_n=%b raw1=%b raw50=%b confirm=%b p1=%b p50=%b pc=%b balance=%0d stock=%0d",
                tick,rst_n,btn_1,btn_50,btn_confirm,dut.p_1,dut.p_50,dut.confirm_pulse,inserted_amount,stock);
            #1;
            $display("AFTER tick=%0d p1=%b p50=%b pc=%b balance=%0d price=%0d stock=%0d low=%b empty=%b dispense=%b decr=%b valid=%b change=%0d",
                tick,dut.p_1,dut.p_50,dut.confirm_pulse,inserted_amount,price,stock,
                insufficient_funds,out_of_stock,dispense,dut.stock_dec_w,change_valid,change_total);
            if (dispense!==(tick==22))
                $fatal(1,"DISPENSE_MISSING tick=%0d expected=1 actual=%b balance=%0d price=%0d",tick,dispense,inserted_amount,price);
            if (dut.p_1!==0 || dut.p_50!==(tick==11) || dut.confirm_pulse!==(tick==19))
                $fatal(1,"Button mismatch");
            if (inserted_amount!==(tick>=12 && tick<=22 ? 50 : 0) || stock!==(tick<23 ? 5 : 4))
                $fatal(1,"Amount or stock mismatch");
            if (out_of_stock!==0 || change_valid!==(tick==23) || change_total!==0 || dut.stock_dec_w!==dispense)
                $fatal(1,"Invalid completion");
        end
        $display("TIMELINE PASS ticks=26 amount=50 price=50 change=0 stock=4");
        $finish;
    end
    initial #1000 $fatal(1,"Timeout");
endmodule
`default_nettype wire
