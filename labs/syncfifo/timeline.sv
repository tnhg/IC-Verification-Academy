`timescale 1ns/1ps
// Pins decide the reference queue. Internal slots are observed solely for teaching.
module timeline;
    reg clk=0, rst_n=0, wr_en=0, rd_en=0;
    reg [7:0] wr_data=0;
    wire [7:0] rd_data;
    wire full, empty;
    wire [2:0] count;
    sync_fifo #(.DEPTH(4), .DATA_W(8)) dut (.*);
    always #5 clk = !clk;

    integer tick=0, size=0, pushed=0, popped=0, cleared=0;
    reg [7:0] q [0:3];
    reg [7:0] last=0;
    task automatic step(input n, w, r, input [7:0] d);
        integer i;
        reg push_ok, pop_ok;
        begin
            @(negedge clk);
            {rst_n,wr_en,rd_en,wr_data}={n,w,r,d};
            #1;
            push_ok = n && w && size<4;
            pop_ok = n && r && size>0;
            $display("TRACE tick=%0d rst_n=%b wr=%b rd=%b din=%02x count=%0d full=%b empty=%b dout=%02x wp=%0d rp=%0d",
                     tick,rst_n,wr_en,rd_en,wr_data,count,full,empty,rd_data,dut.wr_ptr,dut.rd_ptr);
            if (count !== size || rd_data !== last || full !== (size==4) || empty !== (size==0))
                $fatal(1,"Unexpected pre-edge value tick=%0d",tick);
            if (!n) begin
                cleared=cleared+size;
                size=0;
                last=0;
            end else begin
                if (pop_ok) begin
                    last=q[0];
                    for (i=1; i<size; i=i+1) q[i-1]=q[i];
                    popped=popped+1;
                    size=size-1;
                end
                if (push_ok) begin
                    q[size]=d;
                    pushed=pushed+1;
                    size=size+1;
                end
            end
            @(posedge clk);
            #1;
            $display("AFTER tick=%0d count=%0d full=%b empty=%b dout=%02x wp=%0d rp=%0d m0=%02x m1=%02x m2=%02x m3=%02x",
                     tick,count,full,empty,rd_data,dut.wr_ptr,dut.rd_ptr,
                     dut.mem[0],dut.mem[1],dut.mem[2],dut.mem[3]);
            if (count !== size || rd_data !== last || full !== (size==4) || empty !== (size==0))
                $fatal(1,"QUEUE_MISMATCH tick=%0d expected_count=%0d got_count=%0d expected_data=%02x got_data=%02x",
                       tick,size,count,last,rd_data);
            tick=tick+1;
        end
    endtask

    initial begin
        // rst_n, wr_en, rd_en, wr_data
        step(0,1,1,'hff);   // 0 reset overrides both requests
        step(1,1,1,'ha1);   // 1 empty: only the write is legal
        step(1,1,0,'hb2);
        step(1,1,0,'hc3);
        step(1,1,0,'hd4);   // 4 full
        step(1,1,0,'hee);   // 5 rejected
        step(1,1,1,'he5);   // 6 full: only the read is legal
        step(1,1,0,'he5);   // 7 producer retries
        step(1,0,1,0);
        step(1,1,1,'hf6);   // 9 both accepted, pop C3 and append F6
        step(1,1,1,'h07);
        step(1,1,1,'h18);   // 11 write pointer wraps from 7 to 0
        repeat (4) step(1,0,1,0);
        step(1,1,0,'h29);
        step(0,1,1,'h3a);   // 17 reset discards one live word, RAM cells persist
        step(1,0,0,0);
        if (pushed!=9 || popped!=8 || cleared!=1 || size!=0)
            $fatal(1,"Missing queue traffic");
        $display("TIMELINE PASS ticks=%0d writes=%0d reads=%0d reset_drops=%0d",tick,pushed,popped,cleared);
        $finish;
    end
    initial #500 $fatal(1,"Watchdog");
endmodule
