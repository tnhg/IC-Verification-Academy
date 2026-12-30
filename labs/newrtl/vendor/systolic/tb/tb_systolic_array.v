`timescale 1ns / 1ps

// End-to-end AXI4-Stream test with a hand-computable case: W is
// diagonal (so C[m][j] = A[m][j] * W[j][j] exactly, easy to check by
// hand), with one diagonal entry (W[3][3]=100.0) picked specifically
// to drive some outputs past Q8.8 range and exercise saturation in
// both directions.
module tb_systolic_array;
    localparam N = 4;
    localparam ACT_WIDTH = 16;
    localparam PSUM_WIDTH = 34;
    localparam LATENCY = 2*N - 1; // 7

    reg clk = 0;
    reg rst;

    reg  [N*ACT_WIDTH-1:0] s_axis_weight_tdata;
    reg                    s_axis_weight_tvalid;
    wire                   s_axis_weight_tready;
    reg                    s_axis_weight_tlast;

    reg  [N*ACT_WIDTH-1:0] s_axis_act_tdata;
    reg                    s_axis_act_tvalid;
    wire                   s_axis_act_tready;
    reg                    s_axis_act_tlast;

    wire [N*ACT_WIDTH-1:0] m_axis_result_tdata;
    wire                   m_axis_result_tvalid;
    reg                    m_axis_result_tready;
    wire                   m_axis_result_tlast;

    integer errors = 0;
    integer checks = 0;
    integer cycle_count;
    integer first_output_cycle;
    integer beats_out;

    systolic_array #(.N(N), .ACT_WIDTH(ACT_WIDTH), .PSUM_WIDTH(PSUM_WIDTH)) dut (
        .clk(clk), .rst(rst),
        .s_axis_weight_tdata(s_axis_weight_tdata), .s_axis_weight_tvalid(s_axis_weight_tvalid),
        .s_axis_weight_tready(s_axis_weight_tready), .s_axis_weight_tlast(s_axis_weight_tlast),
        .s_axis_act_tdata(s_axis_act_tdata), .s_axis_act_tvalid(s_axis_act_tvalid),
        .s_axis_act_tready(s_axis_act_tready), .s_axis_act_tlast(s_axis_act_tlast),
        .m_axis_result_tdata(m_axis_result_tdata), .m_axis_result_tvalid(m_axis_result_tvalid),
        .m_axis_result_tready(m_axis_result_tready), .m_axis_result_tlast(m_axis_result_tlast)
    );

    always #5 clk = ~clk;
    always @(posedge clk) if (!rst) cycle_count = cycle_count + 1;

    // Measured, not assumed: record the cycle the first activation beat
    // is actually consumed, so the latency check below doesn't depend on
    // correctly hand-counting this testbench's own weight-load preamble.
    reg first_consume_seen = 0;
    integer first_consumed_cycle;
    always @(posedge clk) begin
        if (rst)
            first_consume_seen <= 1'b0;
        else if (!first_consume_seen && s_axis_act_tvalid && s_axis_act_tready) begin
            first_consume_seen   <= 1'b1;
            first_consumed_cycle <= cycle_count;
        end
    end

    task check(input signed [17:0] actual, input signed [17:0] expected, input [127:0] name);
        begin
            checks = checks + 1;
            if (actual !== expected) begin
                errors = errors + 1;
                $display("FAIL [%0s] got=%0d expected=%0d", name, actual, expected);
            end
        end
    endtask

    function signed [ACT_WIDTH-1:0] lane(input [N*ACT_WIDTH-1:0] beat, input integer idx);
        lane = beat[idx*ACT_WIDTH +: ACT_WIDTH];
    endfunction

    // Packs 4 lanes in natural column order (c0 is column 0, at the LSB)
    // into one beat -- avoids hand-reversing a {c3,c2,c1,c0} concatenation
    // at every call site, which is exactly how the first draft of this
    // testbench got weight beats backwards (see architecture notes).
    function [N*ACT_WIDTH-1:0] pack4;
        input signed [ACT_WIDTH-1:0] c0, c1, c2, c3;
        pack4 = {c3, c2, c1, c0};
    endfunction

    initial begin
        rst = 1; cycle_count = 0;
        s_axis_weight_tdata = 0; s_axis_weight_tvalid = 0; s_axis_weight_tlast = 0;
        s_axis_act_tdata = 0; s_axis_act_tvalid = 0; s_axis_act_tlast = 0;
        m_axis_result_tready = 1;
        @(negedge clk); @(negedge clk);
        rst = 0;

        // ---- weight load: diag(1, 1, 2, 100), presented row3..row0 ----
        // pack4 args are (col0, col1, col2, col3) in natural order.
        @(negedge clk);
        s_axis_weight_tdata = pack4(16'sd0, 16'sd0, 16'sd0, 16'sd25600); // row3 = [0,0,0,100]
        s_axis_weight_tvalid = 1;
        @(negedge clk);
        s_axis_weight_tdata = pack4(16'sd0, 16'sd0, 16'sd512, 16'sd0);   // row2 = [0,0,2,0]
        @(negedge clk);
        s_axis_weight_tdata = pack4(16'sd0, 16'sd256, 16'sd0, 16'sd0);   // row1 = [0,1,0,0]
        @(negedge clk);
        s_axis_weight_tdata = pack4(16'sd256, 16'sd0, 16'sd0, 16'sd0);   // row0 = [1,0,0,0]
        s_axis_weight_tlast = 1;
        @(negedge clk);
        s_axis_weight_tvalid = 0;
        s_axis_weight_tlast = 0;

        // ---- stream 4 activation rows ----
        // row0 = [1,2,3,4], row1 = [5,6,7,8], row2 = [0,0,0,100] (positive
        // saturation via W[3][3]=100), row3 = [0,0,0,-100] (negative sat)
        @(negedge clk);
        s_axis_act_tvalid = 1;
        s_axis_act_tdata = pack4(16'sd256, 16'sd512, 16'sd768, 16'sd1024);
        @(negedge clk);
        s_axis_act_tdata = pack4(16'sd1280, 16'sd1536, 16'sd1792, 16'sd2048);
        @(negedge clk);
        s_axis_act_tdata = pack4(16'sd0, 16'sd0, 16'sd0, 16'sd25600);
        @(negedge clk);
        s_axis_act_tdata = pack4(16'sd0, 16'sd0, 16'sd0, -16'sd25600);
        s_axis_act_tlast = 1;
        @(negedge clk);
        s_axis_act_tvalid = 0;
        s_axis_act_tlast = 0;

        // ---- collect exactly 4 output beats, checking each against
        // the hand-computed expected result ----
        beats_out = 0;
        first_output_cycle = -1;
        while (beats_out < 4) begin
            @(negedge clk);
            if (m_axis_result_tvalid) begin
                if (first_output_cycle == -1)
                    first_output_cycle = cycle_count;
                case (beats_out)
                    0: begin
                        check(lane(m_axis_result_tdata, 0), 256,  "row0_col0");
                        check(lane(m_axis_result_tdata, 1), 512,  "row0_col1");
                        check(lane(m_axis_result_tdata, 2), 1536, "row0_col2");
                        check(lane(m_axis_result_tdata, 3), 32767, "row0_col3_saturate_high");
                        check(m_axis_result_tlast, 0, "row0_tlast");
                    end
                    1: begin
                        check(lane(m_axis_result_tdata, 0), 1280, "row1_col0");
                        check(lane(m_axis_result_tdata, 1), 1536, "row1_col1");
                        check(lane(m_axis_result_tdata, 2), 3584, "row1_col2");
                        check(lane(m_axis_result_tdata, 3), 32767, "row1_col3_saturate_high");
                        check(m_axis_result_tlast, 0, "row1_tlast");
                    end
                    2: begin
                        check(lane(m_axis_result_tdata, 0), 0, "row2_col0");
                        check(lane(m_axis_result_tdata, 1), 0, "row2_col1");
                        check(lane(m_axis_result_tdata, 2), 0, "row2_col2");
                        check(lane(m_axis_result_tdata, 3), 32767, "row2_col3_saturate_high");
                        check(m_axis_result_tlast, 0, "row2_tlast");
                    end
                    3: begin
                        check(lane(m_axis_result_tdata, 0), 0, "row3_col0");
                        check(lane(m_axis_result_tdata, 1), 0, "row3_col1");
                        check(lane(m_axis_result_tdata, 2), 0, "row3_col2");
                        check(lane(m_axis_result_tdata, 3), -32768, "row3_col3_saturate_low");
                        check(m_axis_result_tlast, 1, "row3_tlast");
                    end
                endcase
                beats_out = beats_out + 1;
            end
        end

        // first output must land exactly LATENCY cycles after the first
        // activation beat was actually consumed (measured above, not
        // assumed -- avoids depending on this testbench's own preamble
        // cycle count)
        checks = checks + 1;
        if (first_output_cycle - first_consumed_cycle !== LATENCY) begin
            errors = errors + 1;
            $display("FAIL [output_latency] consumed_at=%0d output_at=%0d got_latency=%0d expected=%0d",
                       first_consumed_cycle, first_output_cycle,
                       first_output_cycle - first_consumed_cycle, LATENCY);
        end

        // ---- backpressure: stream two more rows on the still-loaded
        // weights, and hold m_axis_result_tready low for a few cycles
        // right as the first of them becomes valid. A stalled beat must
        // hold its exact value (no glitch, no data loss) until tready
        // returns, and the second beat must still arrive correctly after. ----
        @(negedge clk);
        s_axis_act_tvalid = 1;
        s_axis_act_tdata = pack4(16'sd2560, 16'sd5120, 16'sd7680, 16'sd10240); // [10,20,30,40]
        @(negedge clk);
        s_axis_act_tdata = pack4(16'sd256, 16'sd256, 16'sd256, 16'sd256);      // [1,1,1,1]
        s_axis_act_tlast = 1;
        @(negedge clk);
        s_axis_act_tvalid = 0;
        s_axis_act_tlast = 0;

        // wait for the first of these two outputs
        while (!m_axis_result_tvalid) @(negedge clk);

        checks = checks + 1;
        if (lane(m_axis_result_tdata, 3) !== 16'sd32767) begin
            errors = errors + 1;
            $display("FAIL [bp_row4_col3_before_stall] got=%0d expected=32767", lane(m_axis_result_tdata, 3));
        end

        // hold tready low for 3 cycles; the beat must not move or change
        m_axis_result_tready = 0;
        repeat (3) begin
            @(negedge clk);
            checks = checks + 1;
            if (!m_axis_result_tvalid || lane(m_axis_result_tdata, 3) !== 16'sd32767) begin
                errors = errors + 1;
                $display("FAIL [bp_held_stable] tvalid=%0b col3=%0d expected_valid=1 expected_col3=32767",
                           m_axis_result_tvalid, lane(m_axis_result_tdata, 3));
            end
        end

        // tready is a combinational input to the DUT: the held beat's
        // data doesn't change until the NEXT posedge, so check it right
        // here, before advancing the clock (matches how riscv-core's
        // testbenches check combinational reads -- #1, don't clock first).
        m_axis_result_tready = 1;
        #1;
        check(lane(m_axis_result_tdata, 0), 2560,  "bp_row4_col0_after_release");
        check(lane(m_axis_result_tdata, 1), 5120,  "bp_row4_col1_after_release");
        check(lane(m_axis_result_tdata, 2), 15360, "bp_row4_col2_after_release");
        check(m_axis_result_tlast, 0, "bp_row4_tlast");

        // this edge is where the transfer actually happens, advancing to row5
        @(negedge clk);
        check(lane(m_axis_result_tdata, 0), 256, "bp_row5_col0");
        check(lane(m_axis_result_tdata, 1), 256, "bp_row5_col1");
        check(lane(m_axis_result_tdata, 2), 512, "bp_row5_col2");
        check(lane(m_axis_result_tdata, 3), 25600, "bp_row5_col3");
        check(m_axis_result_tlast, 1, "bp_row5_tlast");

        if (errors == 0)
            $display("SYSTOLIC_ARRAY TB: PASS (%0d checks)", checks);
        else
            $display("SYSTOLIC_ARRAY TB: FAIL (%0d/%0d checks failed)", errors, checks);

        $finish;
    end
endmodule
