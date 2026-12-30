`timescale 1ns / 1ps

// Q8.8 helper: raw = value * 256. All checks below work in raw integer
// terms (what the RTL actually sees) with the real value noted in comments.
module tb_pe;
    localparam ACT_WIDTH  = 16;
    localparam PSUM_WIDTH = 34;

    reg clk = 0;
    reg rst;
    reg pipe_en;
    reg weight_load;
    reg signed [ACT_WIDTH-1:0] weight_shift_in;
    wire signed [ACT_WIDTH-1:0] weight_shift_out;
    reg signed [ACT_WIDTH-1:0] west_act_in;
    wire signed [ACT_WIDTH-1:0] east_act_out;
    reg signed [PSUM_WIDTH-1:0] north_psum_in;
    wire signed [PSUM_WIDTH-1:0] south_psum_out;

    integer errors = 0;
    integer checks = 0;

    pe #(.ACT_WIDTH(ACT_WIDTH), .PSUM_WIDTH(PSUM_WIDTH)) dut (
        .clk(clk), .rst(rst), .pipe_en(pipe_en), .weight_load(weight_load),
        .weight_shift_in(weight_shift_in), .weight_shift_out(weight_shift_out),
        .west_act_in(west_act_in), .east_act_out(east_act_out),
        .north_psum_in(north_psum_in), .south_psum_out(south_psum_out)
    );

    always #5 clk = ~clk;

    task check(input signed [63:0] actual, input signed [63:0] expected, input [127:0] name);
        begin
            checks = checks + 1;
            if (actual !== expected) begin
                errors = errors + 1;
                $display("FAIL [%0s] got=%0d expected=%0d", name, actual, expected);
            end
        end
    endtask

    initial begin
        rst = 1; pipe_en = 1; weight_load = 0;
        weight_shift_in = 0; west_act_in = 0; north_psum_in = 0;
        @(negedge clk);
        @(negedge clk);
        rst = 0;

        // reset must clear everything
        #1;
        check(weight_shift_out, 0, "reset_weight_shift_out");
        check(east_act_out, 0, "reset_east_act_out");
        check(south_psum_out, 0, "reset_south_psum_out");

        // weight load: shift 2.0 (raw 512) in, must appear on
        // weight_shift_out next cycle (shift-register behavior)
        weight_load = 1;
        weight_shift_in = 16'sd512; // 2.0
        @(negedge clk);
        #1 check(weight_shift_out, 512, "weight_shift_out_after_one_cycle");

        weight_shift_in = 16'sd0; // stop driving new values
        weight_load = 0;

        // streaming: west_act_in=3.5 (raw 896), weight_reg should now
        // hold 2.0 (raw 512, captured on the load cycle above).
        // product = 3.5 * 2.0 = 7.0 -> raw Q16.16 = 7*65536=458752,
        // + psum_in(0) = 458752
        north_psum_in = 0;
        west_act_in = 16'sd896; // 3.5
        @(negedge clk);
        #1;
        check(south_psum_out, 458752, "macc_3p5_times_2p0");
        check(east_act_out, 896, "act_forwarded_east");

        // negative weight: reload with -1.0 (raw -256)
        weight_load = 1;
        weight_shift_in = -16'sd256;
        @(negedge clk);
        weight_load = 0;

        // west_act_in=5.0 (raw 1280), psum_in = 100000 (some nonzero
        // running total), product = 5.0 * -1.0 = -5.0 -> raw -327680
        north_psum_in = 100000;
        west_act_in = 16'sd1280; // 5.0
        @(negedge clk);
        #1 check(south_psum_out, 100000 - 327680, "macc_negative_weight");

        // pipe_en=0 must freeze every output, even with new inputs presented
        north_psum_in = 999999;
        west_act_in = 16'sd1;
        pipe_en = 0;
        @(negedge clk);
        #1 check(south_psum_out, 100000 - 327680, "pipe_en_low_holds_psum");
        check(east_act_out, 1280, "pipe_en_low_holds_act");

        if (errors == 0)
            $display("PE TB: PASS (%0d checks)", checks);
        else
            $display("PE TB: FAIL (%0d/%0d checks failed)", errors, checks);

        $finish;
    end
endmodule
