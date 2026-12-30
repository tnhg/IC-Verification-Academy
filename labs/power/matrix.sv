// Record every simultaneous input mask from a known state and wait slot.
// Python independently predicts the transition, event count and output pins.
module matrix;
    reg clk=0, rst_n=0, request_on=0, request_off=0, power_good=0, clock_ok=0;
    reg reset_done=0, fault=0, clear_fault=0;
    reg [15:0] cfg_timeout=3;
    wire power_enable, clock_enable, reset_release_n, isolate, ready, fault_latched;
    wire [2:0] state_dbg;
    wire [31:0] fault_events;
    wire [4:0] gates={power_enable,clock_enable,reset_release_n,isolate,ready};
    power_island_fsm dut (.*);
    always #5 clk = !clk;
    reg [2:0] before_state;
    reg [4:0] before_gates;
    reg before_latched;
    reg [31:0] before_events;
    integer fd, records=0;

    task automatic approach(input active, input [6:0] pins);
        begin
            @(negedge clk);
            rst_n=active;
            {request_on,request_off,power_good,clock_ok,reset_done,fault,clear_fault}=pins;
            @(posedge clk);
            #1;
        end
    endtask

    task automatic sample(input integer start, terminal, input [6:0] pins);
        begin
            approach(0,0);
            if (start==6) approach(1,7'b0000010);
            else begin
                if (start>=1) approach(1,7'b1000000);
                if (start>=2) approach(1,7'b0010000);
                if (start>=3) approach(1,7'b0001000);
                if (start>=4) approach(1,7'b0000100);
                if (start>=5) approach(1,7'b0100000);
            end
            if (terminal) repeat (2) approach(1,0);
            @(negedge clk);
            rst_n=1;
            {request_on,request_off,power_good,clock_ok,reset_done,fault,clear_fault}=pins;
            #1;
            if (state_dbg !== start) $fatal(1,"Wrong starting state");
            before_state=state_dbg;
            before_gates=gates;
            before_latched=fault_latched;
            before_events=fault_events;
            @(posedge clk);
            #1;
            $fdisplay(fd,"%0d %0d %07b %05b %0d %0d %0d %05b %0d %0d",
                      before_state,terminal,pins,before_gates,before_latched,before_events,
                      state_dbg,gates,fault_latched,fault_events);
            records=records+1;
        end
    endtask

    initial begin
        fd=$fopen("transitions.txt","w");
        if (!fd) $fatal(1,"Cannot open transition log");
        for (integer stage=0; stage<7; stage=stage+1)
            for (integer pins=0; pins<128; pins=pins+1) sample(stage,0,pins);
        for (integer stage=1; stage<=3; stage=stage+1)
            for (integer pins=0; pins<128; pins=pins+1) sample(stage,1,pins);
        $fclose(fd);
        if (records!=1280) $fatal(1,"Missing cases");
        $display("MATRIX CAPTURE rows=%0d",records);
        $finish;
    end
    initial #120000 $fatal(1,"Watchdog");
endmodule
