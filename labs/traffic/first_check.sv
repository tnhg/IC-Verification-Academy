`timescale 1ns/1ps
// Only the seventh observation is a target for these rules.
module first_check;
    reg clk = 0, rst_n = 1;
    wire [2:0] ns, ew;
    traffic_light_controller #(
        .GREEN_CYCLES(4), .YELLOW_CYCLES(2), .ALL_RED_CYCLES(1)
    ) dut (.clk(clk), .rst_n(rst_n), .ns_light(ns), .ew_light(ew));

    always #5 clk = ~clk;
    integer step, mask;
    reg [2:0] failed;
    initial begin
        #1 rst_n = 0;
        repeat (2) @(posedge clk);
        @(negedge clk);
        rst_n = 1;
        #1;
        for (step = 1; step <= 7; step = step + 1) begin
            if (step > 1) begin
                @(posedge clk);
                #2;
            end
            $display("LIGHT step=%0d ns=%0d got=%b/%b", step, $time, ns, ew);
        end

        // Low bit: simultaneous greens. Next bits: NS and EW must be red.
        failed[0] = (ns[0] && ew[0]) !== 1'b0;
        failed[1] = ns !== 3'b100;
        failed[2] = ew !== 3'b100;
        for (mask = 0; mask < 8; mask = mask + 1)
            $display("CHECK rules=%03b alarm=%b", mask[2:0], |(failed & mask[2:0]));
        $finish;
    end
    initial #200 $fatal(1, "clock stalled");
endmodule
