// Test acknowledgments at deadline - 1, deadline, and deadline + 1.
// Every preceding phase also waits until its last legal edge.
module deadline;
    reg clk=0, rst_n=0, request_on=0, request_off=0, power_good=0, clock_ok=0;
    reg reset_done=0, fault=0, clear_fault=0;
    reg [15:0] cfg_timeout;
    wire power_enable, clock_enable, reset_release_n, isolate, ready, fault_latched;
    wire [2:0] state_dbg;
    wire [31:0] fault_events;
    power_island_fsm dut (.*);
    always #5 clk = !clk;

    integer trials=0, advances=0, expired=0, edges=0;
    integer settings[0:8];
    task automatic step(input integer command, expected);
        reg [4:0] gates;
        begin
            @(negedge clk);
            rst_n = command >= 0;
            request_on = command == 0;
            power_good = command == 1;
            clock_ok = command == 2;
            reset_done = command == 3;
            @(posedge clk);
            #1;
            edges = edges+1;
            case (expected)
                0,6: gates=5'b00010;
                1: gates=5'b10010;
                2: gates=5'b11010;
                3: gates=5'b11110;
                4: gates=5'b11101;
                default: $fatal(1,"Bad test state");
            endcase
            if (state_dbg !== expected || fault_latched !== (expected==6) ||
                fault_events !== (expected==6 ? 32'd1 : 32'd0) ||
                {power_enable,clock_enable,reset_release_n,isolate,ready} !== gates)
                $fatal(1,"Deadline mismatch trial=%0d edge=%0d cfg=%0d expected=%0d got=%0d",
                       trials,edges,cfg_timeout,expected,state_dbg);
        end
    endtask

    task automatic trial(input integer setting, target, offset);
        integer n, phase, slot;
        begin
            cfg_timeout=setting;
            n = setting<2 ? 2 : setting;
            step(-1,0);
            step(0,1);
            for (phase=1; phase<target; phase=phase+1) begin
                repeat (n-1) step(4,phase);
                step(phase,phase+1);
            end
            slot = n + offset;
            if (offset==1) begin
                repeat (n-1) step(4,target);
                step(4,6);
                step(target,6);  // Late acknowledgment cannot clear the sticky fault.
                expired=expired+1;
            end else begin
                repeat (slot-1) step(4,target);
                step(target,target+1);
                advances=advances+1;
            end
            trials=trials+1;
        end
    endtask

    initial begin
        settings[0]=0; settings[1]=1; settings[2]=2;
        settings[3]=3; settings[4]=4; settings[5]=255;
        settings[6]=256; settings[7]=32768; settings[8]=65535;
        for (integer i=0; i<9; i=i+1) begin
            for (integer p=1; p<=3; p=p+1)
                for (integer delay=-1; delay<=1; delay=delay+1)
                    trial(settings[i],p,delay);
            $display("WINDOW cfg=%0d trials=%0d advances=%0d expired=%0d edges=%0d",
                     settings[i],trials,advances,expired,edges);
        end
        if (trials!=81 || advances!=54 || expired!=27) $fatal(1,"Incomplete sweep");
        $display("DEADLINE PASS trials=%0d advances=%0d expired=%0d edges=%0d",
                 trials,advances,expired,edges);
        $finish;
    end
    initial #20000000 $fatal(1,"Watchdog");
endmodule
