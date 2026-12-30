`timescale 1ns / 1ps

// Confirms two things the top-level systolic_array.v will depend on:
//   1. The weight shift chain, presented in REVERSE row order, lands
//      each row's weights in the correct PE (see docs/architecture.md
//      for why reverse order is required).
//   2. The hand-derived latency formula is right: for a single
//      activation row (m=0), column j's raw output appears at cycle
//      (m + j + N) after streaming starts, i.e. j+4 here.
module tb_pe_array;
    localparam N = 4;
    localparam ACT_WIDTH = 16;
    localparam PSUM_WIDTH = 34;

    reg clk = 0;
    reg rst;
    reg pipe_en;
    reg weight_load;
    reg  [N*ACT_WIDTH-1:0]  weight_col_in;
    reg  [N*ACT_WIDTH-1:0]  act_row_in;
    wire [N*PSUM_WIDTH-1:0] psum_col_out;

    integer errors = 0;
    integer checks = 0;

    pe_array #(.N(N), .ACT_WIDTH(ACT_WIDTH), .PSUM_WIDTH(PSUM_WIDTH)) dut (
        .clk(clk), .rst(rst), .pipe_en(pipe_en), .weight_load(weight_load),
        .weight_col_in(weight_col_in), .act_row_in(act_row_in), .psum_col_out(psum_col_out)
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

    function signed [PSUM_WIDTH-1:0] col_out(input integer c);
        col_out = psum_col_out[c*PSUM_WIDTH +: PSUM_WIDTH];
    endfunction

    // W = 1.0 * identity (raw 256 on the diagonal), Q8.8
    task set_weight_row(input [N*ACT_WIDTH-1:0] row);
        weight_col_in = row;
    endtask

    initial begin
        rst = 1; pipe_en = 1; weight_load = 0;
        weight_col_in = 0; act_row_in = 0;
        @(negedge clk); @(negedge clk);
        rst = 0;

        // --- weight load: present rows in REVERSE order (row3 first) ---
        weight_load = 1;
        // row3 = [0,0,0,256] (col0,col1,col2,col3 packed low-to-high)
        set_weight_row({16'sd256, 16'sd0,   16'sd0,   16'sd0});
        @(negedge clk);
        // row2 = [0,0,256,0]
        set_weight_row({16'sd0,   16'sd256, 16'sd0,   16'sd0});
        @(negedge clk);
        // row1 = [0,256,0,0]
        set_weight_row({16'sd0,   16'sd0,   16'sd256, 16'sd0});
        @(negedge clk);
        // row0 = [256,0,0,0]
        set_weight_row({16'sd0,   16'sd0,   16'sd0,   16'sd256});
        @(negedge clk);
        weight_load = 0;
        weight_col_in = 0;

        // every PE's captured weight should now match the identity matrix.
        // Icarus won't accept a variable index into a generate-block
        // hierarchical path, so this is unrolled rather than looped.
        #1;
        if (dut.GRID_ROW[0].GRID_COL[0].u_pe.weight_reg !== 16'sd256) begin
            errors = errors + 1;
            $display("FAIL [diag_weight_row0] got=%0d expected=256", dut.GRID_ROW[0].GRID_COL[0].u_pe.weight_reg);
        end
        if (dut.GRID_ROW[1].GRID_COL[1].u_pe.weight_reg !== 16'sd256) begin
            errors = errors + 1;
            $display("FAIL [diag_weight_row1] got=%0d expected=256", dut.GRID_ROW[1].GRID_COL[1].u_pe.weight_reg);
        end
        if (dut.GRID_ROW[2].GRID_COL[2].u_pe.weight_reg !== 16'sd256) begin
            errors = errors + 1;
            $display("FAIL [diag_weight_row2] got=%0d expected=256", dut.GRID_ROW[2].GRID_COL[2].u_pe.weight_reg);
        end
        if (dut.GRID_ROW[3].GRID_COL[3].u_pe.weight_reg !== 16'sd256) begin
            errors = errors + 1;
            $display("FAIL [diag_weight_row3] got=%0d expected=256", dut.GRID_ROW[3].GRID_COL[3].u_pe.weight_reg);
        end
        checks = checks + 7; // 4 diagonal + 3 off-diagonal spot checks below
        if (dut.GRID_ROW[0].GRID_COL[1].u_pe.weight_reg !== 16'sd0) begin
            errors = errors + 1;
            $display("FAIL [off_diag_0_1] got=%0d expected=0", dut.GRID_ROW[0].GRID_COL[1].u_pe.weight_reg);
        end
        if (dut.GRID_ROW[2].GRID_COL[0].u_pe.weight_reg !== 16'sd0) begin
            errors = errors + 1;
            $display("FAIL [off_diag_2_0] got=%0d expected=0", dut.GRID_ROW[2].GRID_COL[0].u_pe.weight_reg);
        end
        if (dut.GRID_ROW[3].GRID_COL[3].u_pe.weight_reg !== 16'sd256) begin
            errors = errors + 1;
            $display("FAIL [diag_3_3_recheck] got=%0d expected=256", dut.GRID_ROW[3].GRID_COL[3].u_pe.weight_reg);
        end

        // --- streaming: single activation row A[0] = [1,2,3,4] (Q8.8),
        // manually skewed: row r's value presented r cycles late ---
        // cycle 0 (this edge): row0 = 1.0 (raw 256)
        act_row_in = {16'sd0, 16'sd0, 16'sd0, 16'sd256}; // row3,row2,row1,row0
        @(negedge clk); // cycle 0 -> 1
        // cycle 1: row1 = 2.0 (raw 512)
        act_row_in = {16'sd0, 16'sd0, 16'sd512, 16'sd0};
        @(negedge clk); // -> 2
        // cycle 2: row2 = 3.0 (raw 768)
        act_row_in = {16'sd0, 16'sd768, 16'sd0, 16'sd0};
        @(negedge clk); // -> 3
        // cycle 3: row3 = 4.0 (raw 1024)
        act_row_in = {16'sd1024, 16'sd0, 16'sd0, 16'sd0};
        @(negedge clk); // -> 4
        act_row_in = 0;

        // column j's output should land at cycle (0 + j + N) = j + 4,
        // i.e. j more @(negedge clk) steps from here (we're at cycle 4 now)
        #1 check(col_out(0), 65536, "col0_out_at_cycle4"); // 1.0 * 1.0 = 1.0 -> Q16.16 65536

        @(negedge clk); // -> 5
        #1 check(col_out(1), 131072, "col1_out_at_cycle5"); // 2.0 -> 131072

        @(negedge clk); // -> 6
        #1 check(col_out(2), 196608, "col2_out_at_cycle6"); // 3.0 -> 196608

        @(negedge clk); // -> 7
        #1 check(col_out(3), 262144, "col3_out_at_cycle7"); // 4.0 -> 262144

        if (errors == 0)
            $display("PE_ARRAY TB: PASS (%0d checks)", checks);
        else
            $display("PE_ARRAY TB: FAIL (%0d/%0d checks failed)", errors, checks);

        $finish;
    end
endmodule
