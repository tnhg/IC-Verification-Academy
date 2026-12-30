// One phase gets a fresh timeout window. Sample controls before every active edge.
module timeline;
    bit clk, rst_n, request_on, request_off, power_good, clock_ok;
    bit reset_done, fault, clear_fault;
    bit [15:0] cfg_timeout;
    wire power_enable, clock_enable, reset_release_n, isolate, ready, fault_latched;
    wire [2:0] state_dbg;
    wire [31:0] fault_events;
    power_island_fsm dut (.*);
    initial forever #5 clk = !clk;

    localparam logic [2:0] OFF=0, POWERING=1, CLOCKING=2, RELEASE=3, RUN=4, FAULT=6;
    int tick=0;
    bit checks_on=0;  // Testbench enables sampling when releasing reset at tick 1.
    wire accept_pg = state_dbg==POWERING && power_good && !fault && !request_off;
    wire accept_ck = state_dbg==CLOCKING && clock_ok && !fault && !request_off;
    wire accept_rd = state_dbg==RELEASE && reset_done && !fault && !request_off;
    wire new_fault = state_dbg!=FAULT && fault;
    wire recover = state_dbg==FAULT && clear_fault && !fault;

    // A concurrent assertion samples registered progress on the *next* rising edge.
    pg_progress: assert property (@(posedge clk) disable iff (!checks_on)
        accept_pg |=> state_dbg==CLOCKING)
        else $fatal(1,"ACK_LOST tick=%0d expected=2 got=%0d",tick,state_dbg);
    ck_progress: assert property (@(posedge clk) disable iff (!checks_on)
        accept_ck |=> state_dbg==RELEASE) else $fatal(1,"CLOCK_ACK_LOST");
    rd_progress: assert property (@(posedge clk) disable iff (!checks_on)
        accept_rd |=> state_dbg==RUN) else $fatal(1,"RESET_ACK_LOST");
    mask_now: assert property (@(posedge clk) disable iff (!checks_on)
        fault |-> !power_enable && !clock_enable && !reset_release_n && isolate && !ready)
        else $fatal(1,"INTERLOCK");
    count_fault: assert property (@(posedge clk) disable iff (!checks_on)
        new_fault |=> state_dbg==FAULT && fault_latched && fault_events==$past(fault_events)+1)
        else $fatal(1,"FAULT_NOT_RECORDED");
    clear_ok: assert property (@(posedge clk) disable iff (!checks_on)
        recover |=> state_dbg==OFF && !fault_latched) else $fatal(1,"RECOVERY");

    int pg_hits=0, ck_hits=0, rd_hits=0, mask_hits=0, fault_hits=0, clear_hits=0;
    task automatic step(input bit [15:0] limit, input bit start_req, stop_req, pg, ck, rd, bad, clr);
        @(negedge clk);
        rst_n = tick != 0;
        if (tick == 1) checks_on = 1;
        cfg_timeout = limit;
        {request_on,request_off,power_good,clock_ok,reset_done,fault,clear_fault} =
            {start_req,stop_req,pg,ck,rd,bad,clr};
        #1;
        $display("TRACE tick=%0d rst_n=%b limit=%0d on=%b off=%b pg=%b ck=%b rd=%b fault=%b clear=%b state=%0d pe=%b ce=%b rel=%b iso=%b ready=%b latched=%b events=%0d",
                 tick,rst_n,cfg_timeout,request_on,request_off,power_good,clock_ok,reset_done,
                 fault,clear_fault,state_dbg,power_enable,clock_enable,reset_release_n,isolate,
                 ready,fault_latched,fault_events);
        if (accept_pg) pg_hits++;
        if (accept_ck) ck_hits++;
        if (accept_rd) rd_hits++;
        if (fault) mask_hits++;
        if (new_fault) fault_hits++;
        if (recover) clear_hits++;
        @(posedge clk);
        #1;
        $display("AFTER tick=%0d state=%0d pe=%b ce=%b rel=%b iso=%b ready=%b latched=%b events=%0d",
                 tick,state_dbg,power_enable,clock_enable,reset_release_n,isolate,ready,fault_latched,fault_events);
        tick++;
    endtask

    initial begin
        //     timeout, on, off, pg, ck, rd, fault, clear
        step(3, 0,0,0,0,0,0,0);          // 0 reset
        step(3, 1,0,0,0,0,0,0);          // 1 start
        repeat (2) step(3, 0,0,0,0,0,0,0);
        step(3, 0,0,1,0,0,0,0);          // 4 power_good arrives on the last legal edge
        repeat (2) step(3, 0,0,1,0,0,0,0);
        step(3, 0,0,1,1,0,0,0);          // 7 clock_ok at the same boundary
        repeat (2) step(3, 0,0,1,1,0,0,0);
        step(3, 0,0,1,1,1,0,0);          // 10 reset_done
        step(3, 0,0,1,1,1,0,0);
        step(3, 0,1,1,1,1,1,1);          // 12 fault overrides shutdown and clear
        step(3, 0,0,0,0,0,1,1);          // 13 persistent fault cannot be cleared
        step(3, 0,0,0,0,0,0,1);          // 14 now clear
        step(3, 1,0,0,0,0,0,0);          // 15 no acknowledgment follows
        repeat (3) step(3, 0,0,0,0,0,0,0);
        step(3, 0,0,0,0,0,0,1);          // 19 clear timeout
        step(1, 1,0,0,0,0,0,0);
        step(1, 0,0,1,0,0,0,0);
        step(1, 0,0,1,1,0,0,0);
        step(1, 0,0,1,1,1,0,0);
        step(1, 0,1,1,1,1,0,0);          // 24 graceful shutdown
        repeat (2) step(1, 0,0,0,0,0,0,0);
        if (pg_hits!=2 || ck_hits!=2 || rd_hits!=2 || mask_hits!=2 || fault_hits!=1 || clear_hits!=2 ||
            state_dbg!=OFF || fault_events!=2 || fault_latched) $fatal(1,"Missing scenario");
        $display("TIMELINE PASS ticks=%0d pg=%0d ck=%0d rd=%0d mask=%0d fault=%0d clear=%0d events=%0d",
                 tick,pg_hits,ck_hits,rd_hits,mask_hits,fault_hits,clear_hits,fault_events);
        $finish;
    end
    initial #500 $fatal(1,"Watchdog");
endmodule
