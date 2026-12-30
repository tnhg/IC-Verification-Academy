// Compare an external fault and active-low reset between clock edges.
module interlock;
    reg clk=0, rst_n=0, request_on=0, request_off=0, power_good=0, clock_ok=0;
    reg reset_done=0, fault=0, clear_fault=0;
    reg [15:0] cfg_timeout=3;
    wire power_enable, clock_enable, reset_release_n, isolate, ready, fault_latched;
    wire [2:0] state_dbg;
    wire [31:0] fault_events;
    wire [4:0] gates={power_enable,clock_enable,reset_release_n,isolate,ready};
    power_island_fsm dut (.*);
    always #5 clk = !clk;

    task automatic check_bus(input [2:0] stage, input [4:0] pins, input sticky, input [31:0] count);
        if (state_dbg !== stage || gates !== pins || fault_latched !== sticky || fault_events !== count)
            $fatal(1,"Unexpected stage, output or fault history at %0t",$time);
    endtask
    task automatic advance(input [6:0] controls);
        begin
            @(negedge clk);
            rst_n=1;
            {request_on,request_off,power_good,clock_ok,reset_done,fault,clear_fault}=controls;
            @(posedge clk);
            #1;
        end
    endtask
    task automatic boot(input [31:0] event_count);
        begin
            advance(7'b1000000);
            advance(7'b0010000);
            advance(7'b0011000);
            advance(7'b0011100);
            check_bus(4,5'b11101,0,event_count);
        end
    endtask

    initial begin
        boot(0);
        // A short pulse masks the outputs immediately but misses the sampling edge.
        @(negedge clk);
        #1 fault=1;
        #1 check_bus(4,5'b00010,0,0);
        #1 fault=0;
        #1 check_bus(4,5'b11101,0,0);
        @(posedge clk);
        #1 check_bus(4,5'b11101,0,0);
        $display("PULSE masked=1 sampled=0 events=%0d",fault_events);

        // A longer pulse spans two rising edges. The event is counted once.
        @(negedge clk);
        #1 fault=1;
        #1 check_bus(4,5'b00010,0,0);
        @(posedge clk);
        #1 check_bus(6,5'b00010,1,1);
        advance(7'b0000011);
        check_bus(6,5'b00010,1,1);
        @(negedge clk);
        fault=0;
        #1 check_bus(6,5'b00010,1,1);
        @(posedge clk);
        #1 check_bus(0,5'b00010,0,1);
        $display("PULSE masked=1 sampled=2 events=%0d",fault_events);

        // Unlike a short fault pulse, asynchronous reset clears state between edges.
        boot(1);
        @(negedge clk);
        #1 rst_n=0;
        #1 check_bus(0,5'b00010,0,0);
        #1 rst_n=1;
        #1 check_bus(0,5'b00010,0,0);
        @(posedge clk);
        #1 check_bus(0,5'b00010,0,0);
        $display("INTERLOCK PASS short=1 held=1 async_reset=1 events=%0d",fault_events);
        $finish;
    end
    initial #500 $fatal(1,"Watchdog");
endmodule
