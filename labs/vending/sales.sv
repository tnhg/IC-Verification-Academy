`timescale 1ns/1ps
`default_nettype none
// Black-box, pin-level transaction checker. Drive on falling edges, sample
// 1 ns after rising edges. All 128 transactions run without replenishing stock.
module sales;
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
    integer id,j,k,fd,prices[0:15],inventory[0:15];
    integer selected=0,balance=0,paid,addition,before_stock,change,decision;
    integer clocks=0,coins=0,sold=0,low=0,empty=0;
    integer status,returned,c50,c10,c5,c1,seen;
    reg [19:0] display_change;

    function automatic [19:0] decimal_digits(input integer value);
        integer n;
        begin
            for(n=0;n<5;n=n+1) begin
                decimal_digits[n*4 +: 4]=value%10;
                value=value/10;
            end
        end
    endfunction

    // Expected values are fixed before the rising edge, from transaction
    // bookkeeping alone. Never wait for DUT flags to decide when to advance.
    task automatic sample(input integer amount,input integer due,input integer vend,
                          input integer shortfall,input integer none,input integer valid);
        begin
            @(posedge clk); #1;
            clocks=clocks+1;
            if (inserted_amount!==amount || change_total!==due ||
                bcd_inserted!==decimal_digits(amount) || bcd_change!==decimal_digits(due))
                $fatal(1,"Amount/display mismatch cycle=%0d id=%0d j=%0d",clocks,id,j);
            if (dispense!==vend || insufficient_funds!==shortfall || out_of_stock!==none || change_valid!==valid)
                $fatal(1,"Bad status cycle=%0d",clocks);
            if (sel_addr!==selected || price!==prices[selected] || stock!==inventory[selected] ||
                (vend && dispensed_product!==selected)) $fatal(1,"Product or stock cycle=%0d",clocks);
            if (coin_out_50*50+coin_out_10*10+coin_out_5*5+coin_out_1!==due ||
                coin_out_10>=5 || coin_out_5>=2 || coin_out_1>=5) $fatal(1,"Change mismatch");
        end
    endtask

    task automatic coin(input integer value);
        integer t;
        begin
            for(t=0;t<15;t=t+1) begin
                @(negedge clk);
                product_sel=id;
                btn_1=t<7 && value==1;
                btn_5=t<7 && value==5;
                btn_10=t<7 && value==10;
                btn_50=t<7 && value==50;
                if(t==7) balance=(balance+value>65535) ? 65535 : balance+value;
                sample(balance,0,0,0,0,0);
            end
            coins=coins+1;
        end
    endtask

    task automatic confirm;
        integer t;
        begin
            status=-1;returned=0;seen=0;c50=0;c10=0;c5=0;c1=0;display_change=0;
            before_stock=inventory[id];
            paid=balance;
            decision=(!before_stock) ? 2 : (paid<prices[id] ? 1 : 0);
            change=decision==2 ? paid : (decision==1 ? 0 : paid-prices[id]);
            for(t=0;t<15;t=t+1) begin
                @(negedge clk);
                btn_confirm=t<7;
                if(t==7) selected=id;
                if(t==10 && decision==0) inventory[id]=inventory[id]-1;
                if((t==10 && decision==0)||(t==9 && decision==2)) balance=0;
                sample(balance,((decision==0 && (t==9||t==10)) || (decision==2 && (t==8||t==9))) ? change : 0,
                    decision==0 && t==9,decision==1 && t==8,decision==2 && t==8,
                    (decision==0 && t==10)||(decision==2 && t==9));
                if (dispense) begin sold=sold+1; status=0; end
                if (insufficient_funds) begin low=low+1; status=1; end
                if (out_of_stock) begin empty=empty+1; status=2; end
                if (change_valid) begin
                    seen=seen+1;returned=change_total;display_change=bcd_change;
                    c50=coin_out_50;c10=coin_out_10;c5=coin_out_5;c1=coin_out_1;
                end
            end
            if(status!==decision || seen!==(status!=1)) $fatal(1,"Incomplete transaction");
            $fdisplay(fd,"%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %05h",
                sel_addr,j,price,before_stock,addition,paid,status,stock,inserted_amount,
                seen,returned,c50,c10,c5,c1,display_change);
        end
    endtask

    initial begin
        prices[0]=50;prices[1]=100;prices[2]=150;prices[3]=200;
        prices[4]=250;prices[5]=300;prices[6]=75;prices[7]=125;
        prices[8]=45;prices[9]=180;prices[10]=220;prices[11]=310;
        prices[12]=90;prices[13]=65;prices[14]=135;prices[15]=500;
        for(id=0;id<16;id=id+1) inventory[id]=(id==3) ? 0 : 5;
        fd=$fopen("sales.txt","w");
        if(!fd) $fatal(1,"Cannot open report");
        repeat(2) @(posedge clk);
        @(negedge clk);rst_n=1;
        sample(0,0,0,0,0,0);
        for(id=0;id<16;id=id+1) begin
            for(j=0;j<8;j=j+1) begin
                case(j)
                    0,6: addition=prices[id]-1;
                    1: addition=(id==3) ? prices[id] : 1;
                    2,7: addition=prices[id]+1;
                    3: addition=prices[id]+85;
                    4: addition=prices[id];
                    5: addition=(id==0) ? 65550 : prices[id]+4;
                endcase
                k=addition;
                while(k>=50) begin coin(50);k=k-50;end
                while(k>=10) begin coin(10);k=k-10;end
                while(k>=5) begin coin(5);k=k-5;end
                while(k>0) begin coin(1);k=k-1;end
                confirm();
            end
        end
        if (sold!=75 || low!=15 || empty!=38) $fatal(1,"Status totals");
        $fclose(fd);
        $display("SALES PASS rows=128 sold=%0d low=%0d empty=%0d coins=%0d clocks=%0d",sold,low,empty,coins,clocks);
        $finish;
    end
    initial #1200000 $fatal(1,"Timeout");
endmodule
`default_nettype wire
