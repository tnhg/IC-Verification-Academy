`timescale 1ns/1ps
module replay #(parameter DEPTH=4);
    reg clk=0, rst_n=0, wr_en=0, rd_en=0;
    reg [7:0] wr_data=0;
    wire [7:0] rd_data;
    wire full, empty;
    wire [$clog2(DEPTH):0] count;
    sync_fifo #(.DEPTH(DEPTH),.DATA_W(8)) dut (.*);
    always #5 clk = !clk;

    integer src, dst, n, i, expect_n, mark;
    integer accepted=0, sent=0, dropped=0, blocked=0, missed=0, dual=0, interrupted=0;
    integer rp, wp, used;
    reg [2:0] ctrl;
    reg [7:0] data, want;
    initial begin
        if (!$value$plusargs("STEPS=%d",n)) $fatal(1,"Missing length");
        src=$fopen("stimulus.txt","r");
        if (!src) $fatal(1,"Missing stimulus");
        if (DEPTH==4) begin
            dst=$fopen("positions.txt","w");
            if (!dst) $fatal(1,"Missing output");
        end
        for (i=0; i<n; i=i+1) begin
            @(negedge clk);
            if ($fscanf(src,"%d %h %d %h %d\n",ctrl,data,expect_n,want,mark)!=5)
                $fatal(1,"Incomplete row=%0d",i);
            {rst_n,wr_en,rd_en}=ctrl;
            wr_data=data;
            #1;
            if (mark) begin
                if (DEPTH!=4) $fatal(1,"Misplaced observation");
                rp=dut.rd_ptr; wp=dut.wr_ptr; used=count;
            end
            if (!rst_n) begin
                dropped=dropped+count;
                if (count!=0) interrupted=interrupted+1;
            end else begin
                if (wr_en && full) blocked=blocked+1;
                if (rd_en && empty) missed=missed+1;
                if (wr_en && !full) accepted=accepted+1;
                if (rd_en && !empty) sent=sent+1;
                if (wr_en && !full && rd_en && !empty) dual=dual+1;
            end
            @(posedge clk);
            #1;
            if (count !== expect_n || rd_data !== want ||
                full !== (expect_n==DEPTH) || empty !== (expect_n==0))
                $fatal(1,"row=%0d expected n=%0d data=%02x got n=%0d data=%02x",
                    i,expect_n,want,count,rd_data);
            if (mark)
                $fdisplay(dst,"%0d %0d %0d %03b %02x %0d %02x",rp,wp,used,ctrl,data,count,rd_data);
        end
        $fclose(src);
        if (DEPTH==4) $fclose(dst);
        if (count!==0 || accepted!==sent+dropped) $fatal(1,"Incomplete drain");
        $display("REPLAY PASS depth=%0d cycles=%0d writes=%0d reads=%0d discarded=%0d reject_w=%0d reject_r=%0d dual=%0d reset_live=%0d",
            DEPTH,n,accepted,sent,dropped,blocked,missed,dual,interrupted);
        $finish;
    end
    initial #3000000 $fatal(1,"Timeout");
endmodule
