`timescale 1ns/1ps
// Observe only the ports. Each frame starts with slot 0, immediately
// after the synchronous reset or the previous frame's final slot.
module pulse_check #(parameter WIDTH = 4);
    localparam PERIOD = 1 << WIDTH;
    reg clk = 0;
    reg reset = 1;
    reg [WIDTH-1:0] duty;
    wire pwm_out;
    reg observed;
    pwm #(.WIDTH(WIDTH)) dut (.clk(clk), .reset(reset), .duty(duty), .pwm_out(pwm_out));
    always #5 clk = !clk;

    // Drive at the falling edge, sample 1 ns after the rising edge.
    // Return at the next falling edge so consecutive calls leave no gap.
    task sample;
        begin
            @(posedge clk);
            #1;
            observed = pwm_out;
            if (observed !== 0 && observed !== 1) $fatal(1, "UNKNOWN output");
            @(negedge clk);
        end
    endtask

    task frame(input integer width_high, input integer next_width);
        integer slot, high, first_high, last_high, mismatch;
        reg [0:PERIOD-1] waveform;
        begin
            high = 0;
            first_high = -1;
            last_high = -1;
            mismatch = -1;
            for (slot = 0; slot < PERIOD; slot = slot + 1) begin
                // Ignore a distracting value until the very last slot.
                duty = (slot == PERIOD-1) ? next_width : (PERIOD-1-width_high);
                sample();
                waveform[slot] = observed;
                if (observed) begin
                    if (high == 0) first_high = slot;
                    high = high + 1;
                    last_high = slot;
                end
                if (observed !== (slot < width_high) && mismatch < 0) mismatch = slot;
            end
            $display("FRAME width=%0d duty=%0d next=%0d high=%0d first=%0d last=%0d",
                     WIDTH, width_high, next_width, high, first_high, last_high);
            if (WIDTH == 4) $display("SLOTS %b", waveform);
            if (mismatch >= 0)
                $fatal(1, "PHASE_MISMATCH width=%0d duty=%0d slot=%0d expected=%0d got=%0d",
                       WIDTH, width_high, mismatch, mismatch < width_high, waveform[mismatch]);
        end
    endtask

    integer d;
    initial begin
        duty = (WIDTH == 8) ? 64 : 0;
        sample();
        if (observed !== 0) $fatal(1, "RESET output not low");
        reset = 0;
        if (WIDTH == 8) begin
            frame(64, 192);
            frame(192, 0);
            $display("CHECK shape PASS slots=512");
        end else begin
            // Sweep all settings, including wraparound 15 -> 0.
            for (d = 0; d < 16; d = d + 1) frame(d, (d + 1) % 16);
            frame(0, 8);
            $display("CHECK boundary PASS slots=272");

            // Interrupt a high pulse. A synchronous reset must not lower
            // pwm_out before the rising edge. The reset also loads duty.
            repeat (2) begin
                sample();
                if (observed !== 1) $fatal(1, "RESET probe must start high");
            end
            reset = 1;
            duty = 3;
            #1;
            if (pwm_out !== 1) $fatal(1, "RESET applied too early");
            sample();
            if (observed !== 0) $fatal(1, "RESET missed at rising edge");
            $display("RESET before_edge=1 after_edge=0 reload=3");
            reset = 0;
            frame(3, 0);
            $display("CHECK sync_reset PASS");
        end
        $finish;
    end
endmodule
