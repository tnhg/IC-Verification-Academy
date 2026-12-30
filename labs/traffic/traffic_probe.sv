`timescale 1ns/1ps
// The reference uses a clock position, never DUT state or counter values.
module traffic_probe #(parameter integer G=4, Y=2, R=1);
    localparam integer HALF = G + Y + R;
    localparam integer PERIOD = 2 * HALF;
    localparam [2:0] RED=3'b100, YELLOW=3'b010, GREEN=3'b001;
    reg clk = 0, rst_n = 1;
    wire [2:0] ns_light, ew_light;
    traffic_light_controller #(
        .GREEN_CYCLES(G), .YELLOW_CYCLES(Y), .ALL_RED_CYCLES(R)
    ) dut (.clk(clk), .rst_n(rst_n), .ns_light(ns_light), .ew_light(ew_light));
    always #5 clk = ~clk;

    task automatic check_lights(input integer age, input bit show);
        integer pos;
        reg [2:0] active, ns, ew;
        begin
            pos = age % HALF;
            active = (pos < G) ? GREEN : (pos < G+Y) ? YELLOW : RED;
            ns = (age % PERIOD < HALF) ? active : RED;
            ew = (age % PERIOD < HALF) ? RED : active;
            if (show) $display("STEP %0d ns=%0d expected=%b/%b got=%b/%b",
                               age+1, $time, ns, ew, ns_light, ew_light);
            if (ns_light !== ns || ew_light !== ew)
                $fatal(1, "LIGHT_MISMATCH step=%0d age=%0d expected=%b/%b got=%b/%b",
                       age+1, age, ns, ew, ns_light, ew_light);
        end
    endtask

    task automatic advance(input integer age, input bit show);
        begin
            @(posedge clk);
            #2;
            check_lights(age, show);
        end
    endtask

    // Entire pulse between rising edges. Recheck the first yellow boundary
    // after every pulse, even when the interrupted outputs were already green.
    task automatic restart(input bit at_negedge);
        integer j;
        begin
            if (!at_negedge) @(negedge clk);
            #1 rst_n = 0;
            #1 check_lights(0, 0);
            #1 rst_n = 1;
            #1 check_lights(0, 0);
            for (j=1; j<=G; j=j+1) advance(j, 0);
        end
    endtask

    integer i, age;
    initial begin
        $display("CONFIG green=%0d yellow=%0d all_red=%0d period=%0d", G, Y, R, PERIOD);
        #1 rst_n = 0;
        #1 check_lights(0, 0);
        repeat (2) @(posedge clk);
        #1 check_lights(0, 0);
        @(negedge clk);
        rst_n = 1;
        #1 check_lights(0, 1);
        for (age=1; age<=3*PERIOD; age=age+1)
            advance(age, age<=PERIOD);
        $display("CYCLE PASS samples=%0d periods=3", 3*PERIOD+1);

        // Interrupt each possible phase position once. A full rising edge
        // with reset asserted sets the starting point for each experiment.
        for (i=0; i<PERIOD; i=i+1) begin
            @(negedge clk);
            rst_n = 0;
            @(posedge clk);
            #1 check_lights(0, 0);
            @(negedge clk);
            rst_n = 1;
            for (age=1; age<=i; age=age+1) advance(age, 0);
            // For i=0, arrange a pulse before the first active rising edge.
            restart(i==0);
        end
        $display("RESET PASS positions=%0d green_boundary=%0d", PERIOD, G);
        $finish;
    end
    initial #100000 $fatal(1, "TIMEOUT");
endmodule
