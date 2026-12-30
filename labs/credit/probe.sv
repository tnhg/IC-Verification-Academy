// Each instance gets its own input file. No hierarchical reads from the DUT.
module run_case #(parameter integer PROFILE=0, DEPTH=3, LIMIT=2) ();
    logic clk=0, rst, s_axis_tvalid, s_axis_tlast, m_link_credit_return;
    logic [31:0] s_axis_tdata;
    logic [3:0] s_axis_tkeep;
    wire s_axis_tready, m_link_valid, m_link_last;
    wire [31:0] m_link_data;
    wire [3:0] m_link_keep;
    wire [$clog2(LIMIT+1)-1:0] credits_available;
    credit_bridge #(.FIFO_DEPTH(DEPTH),.MAX_CREDITS(LIMIT)) dut (.*);
    if (LIMIT==1) begin : singleton
        // The range 0..1 is implicit in this one-bit port. Assert both
        // nontrivial safety rules, in addition to the exact ledger below.
        always @(posedge clk) if (!rst) begin
            assert (!m_link_valid || credits_available==1'b1);
            assert (!m_link_credit_return || m_link_valid || credits_available==1'b0);
        end
    end else begin : multiple
        creditbridge_assertions #(.MAX_CREDITS(LIMIT)) safety (.*);
    end

    integer fd, tick, length, active_profile, level, balance;
    integer accepted=0, sent=0, dropped=0, stalls=0, swaps=0, paired=0, pending=0;
    logic can_take, must_send, last;
    logic [31:0] data;
    logic [3:0] keep;
    bit trace_on, push, pop;
    initial begin
        if (!$value$plusargs("profile=%d",active_profile)) $fatal(1,"missing profile");
        if (active_profile==PROFILE) begin
            trace_on=$test$plusargs("trace");
            if (!$value$plusargs("length=%d",length) || length<=0) $fatal(1,"bad length");
            fd=$fopen("vectors.txt","r");
            if (fd==0) $fatal(1,"no vectors");
            for (tick=0;tick<length;tick++) begin
                if ($fscanf(fd,"%b %b %h %h %b %b %d %b %b %h %h %b %d\n",
                    rst,s_axis_tvalid,s_axis_tdata,s_axis_tkeep,s_axis_tlast,m_link_credit_return,
                    balance,can_take,must_send,data,keep,last,level)!=13) $fatal(1,"short input");
                #5;
                clk=1;
                push=!rst && s_axis_tvalid && s_axis_tready;
                pop=!rst && m_link_valid;
                if (trace_on)
                    $display("TRACE tick=%0d rst=%b valid=%b ready=%b in=%08h/%h/%b ret=%b credits=%0d push=%b send=%b out=%08h/%h/%b level=%0d",
                        tick,rst,s_axis_tvalid,s_axis_tready,s_axis_tdata,s_axis_tkeep,s_axis_tlast,
                        m_link_credit_return,credits_available,push,pop,
                        pop ? m_link_data : 0,pop ? m_link_keep : 4'h0,pop && m_link_last,pending);
                if (pending!=level) $fatal(1,"BAD_QUEUE tick=%0d",tick);
                if (rst) begin
                    dropped+=pending;
                    pending=0;
                end else begin
                    if (int'(credits_available)!=balance || s_axis_tready!==can_take || pop!==must_send)
                        $fatal(1,"CONTROL tick=%0d level=%0d expected_credit=%0d",tick,level,balance);
                    if (pop && {m_link_data,m_link_keep,m_link_last}!=={data,keep,last})
                        $fatal(1,"BEAT_MISMATCH tick=%0d expected=%08h/%h/%b actual=%08h/%h/%b",
                               tick,data,keep,last,m_link_data,m_link_keep,m_link_last);
                    if (push && pop && pending==DEPTH) swaps++;
                    if (pop && m_link_credit_return) paired++;
                    if (s_axis_tvalid && !s_axis_tready) stalls++;
                    if (pop) begin sent++; pending--; end
                    if (push) begin accepted++; pending++; end
                end
                #1;
                if (trace_on)
                    $display("AFTER tick=%0d credits=%0d level=%0d link=%b head=%08h/%h/%b",
                             tick,credits_available,pending,m_link_valid,
                             m_link_valid ? m_link_data : 0,m_link_valid ? m_link_keep : 4'h0,
                             m_link_valid && m_link_last);
                #4;
                clk=0;
            end
            if ($fgetc(fd)!=-1) $fatal(1,"extra input");
            $fclose(fd);
            if (pending!=0 || m_link_valid || int'(credits_available)!=LIMIT || accepted!=sent+dropped)
                $fatal(1,"DRAIN pending=%0d credits=%0d",pending,credits_available);
            $display("PROBE PASS profile=%0d cycles=%0d accepted=%0d sent=%0d dropped=%0d stalls=%0d swaps=%0d paired=%0d",
                    PROFILE,length,accepted,sent,dropped,stalls,swaps,paired);
            $finish;
        end
    end
endmodule

module probe;
    run_case #(.PROFILE(0),.DEPTH(3),.LIMIT(2)) p0();
    run_case #(.PROFILE(1),.DEPTH(1),.LIMIT(1)) p1();
    run_case #(.PROFILE(2),.DEPTH(5),.LIMIT(8)) p2();
    run_case #(.PROFILE(3),.DEPTH(8),.LIMIT(8)) p3();
endmodule
