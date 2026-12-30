`timescale 1ns/1ps
module probes #(parameter integer W=4);
    reg clk=0, rst_n=1, start=0;
    reg [W-1:0] a=0, b=1;
    wire [W-1:0] q,r;
    wire done;
    integer x,y,count=0;
    divider #(.D_WIDTH(W)) dut(.i_clk(clk),.i_rstn(rst_n),.i_start(start),
        .i_dividend(a),.i_divisor(b),.o_quotient(q),.o_remainder(r),.o_done(done));
    always #5 clk=~clk;

    task automatic launch(input integer lhs,rhs);
        begin
            a=lhs; b=rhs; start=1;
            @(negedge clk);
            start=0;
            if (done !== 0 || q !== 0 || r !== 0) $fatal(1,"START_FAIL");
        end
    endtask

    // Characterize one conversion with an independent Euclidean identity.
    // No use of division or modulo. Check timing and unknown bits too.
    task automatic convert(input integer lhs,rhs,input integer trace);
        integer k,eq,er,got_q,got_r;
        begin
            launch(lhs,rhs);
            for(k=1;k<=W;k=k+1) begin
                // Deliberately try a second request while busy. Unselected
                // input changes must not corrupt the operands already latched.
                a=~lhs; b=1; start=(k==2);
                @(negedge clk);
                if (done !== (k==W)) $fatal(1,"DONE_TIMING W=%0d tick=%0d",W,k);
                if (trace) begin
                    case(k)
                      1: begin eq=0; er=1; end
                      2: begin eq=1; er=0; end
                      3: begin eq=2; er=0; end
                      4: begin eq=4; er=1; end
                    endcase
                    $display("TRACE tick=%0d count=%0d q=%0d r=%0d done=%b", k,dut.count_q,q,r,done);
                    if(q !== eq || r !== er || dut.count_q !== W-k)
                        $fatal(1,"STEP_MISMATCH tick=%0d expected_q=%0d expected_r=%0d got_q=%0d got_r=%0d", k,eq,er,q,r);
                end
            end
            got_q=q; got_r=r;
            if ((got_q*rhs+got_r)!==lhs || !(got_r<rhs))
                $fatal(1,"IDENTITY_FAIL W=%0d a=%0d b=%0d q=%0d r=%0d",W,lhs,rhs,q,r);
            count=count+1;
            start=0;
            @(negedge clk);
            if (done !== 0) $fatal(1,"DONE_STUCK");
        end
    endtask
    initial begin
        #2 rst_n=0;
        #1;
        if (done !== 0 || q !== 0 || r !== 0) $fatal(1,"INITIAL_RESET");
        @(negedge clk); rst_n=1;
        if ($test$plusargs("trace")) begin
            convert(13,3,1);
            $display("TRACE PASS 13=4*3+1 busy_request_ignored=1");
        end else if ($test$plusargs("abort")) begin
            launch(13,3);
            repeat(2) @(negedge clk);
            if (q !== 1 || r !== 0 || done !== 0) $fatal(1,"BAD_ABORT_POINT");
            #2 rst_n=0;
            #1;
            if (q !== 0 || r !== 0 || done !== 0 || dut.count_q !== 0) $fatal(1,"ASYNC_RESET");
            @(negedge clk); rst_n=1;
            repeat(W+1) begin
                @(negedge clk);
                if (done !== 0) $fatal(1,"STALE_DONE");
            end
            convert(15,4,0);
            if (q !== 3 || r !== 3) $fatal(1,"BAD_RESTART");
            $display("RESET PASS interrupted=13/3 stale_done=0 restarted=15/4 q=3 r=3");
        end else begin
            for(x=0;x<(1<<W);x=x+1)
                for(y=1;y<(1<<W);y=y+1) convert(x,y,0);
            if (count!==((1<<W)*((1<<W)-1))) $fatal(1,"COUNT");
            $display("SWEEP PASS width=%0d pairs=%0d latency=%0d",W,count,W);
        end
        $finish;
    end
endmodule
