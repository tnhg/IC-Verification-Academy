`timescale 1ns / 1ps

// Raw NxN grid of PEs -- wiring only, no control FSM and no AXI. Kept
// separate and independently testable, same reasoning as riscv-core's
// module split: easier to verify a dumb grid in isolation than debug
// grid wiring and streaming control at the same time.
//
// Ports are flat concatenated buses (element c at [c*WIDTH +: WIDTH]),
// not unpacked array ports, to stay in plain Verilog-2001 rather than
// lean on a SystemVerilog port feature.
//
//   weight_col_in[c]: this cycle's weight-shift value entering column c
//                      at PE[0][c] (only meaningful while weight_load=1)
//   act_row_in[r]:    this cycle's activation entering row r at PE[r][0]
//                      (only meaningful while weight_load=0)
//   psum_col_out[c]:  raw (not yet deskewed or quantized) partial sum
//                      leaving column c at PE[N-1][c]
module pe_array #(
    parameter N          = 4,
    parameter ACT_WIDTH  = 16,
    parameter PSUM_WIDTH = 34
) (
    input  wire                          clk,
    input  wire                          rst,
    input  wire                          pipe_en,
    input  wire                          weight_load,

    input  wire [N*ACT_WIDTH-1:0]        weight_col_in,
    input  wire [N*ACT_WIDTH-1:0]        act_row_in,
    output wire [N*PSUM_WIDTH-1:0]       psum_col_out
);
    genvar r, c;

    // act_h[row][0..N]: node 0 is the row's external input, node N is
    // the (unused) output past the last column.
    wire signed [ACT_WIDTH-1:0] act_h [0:N-1][0:N];
    // psum_v[0..N][col]: node 0 is tied to zero (no incoming sum for
    // row 0), node N is the column's raw output.
    wire signed [PSUM_WIDTH-1:0] psum_v [0:N][0:N-1];
    // weight_v[0..N][col]: node 0 is the column's external shift-in;
    // node N (PE[N-1]'s shift-out) is left unconnected.
    wire signed [ACT_WIDTH-1:0] weight_v [0:N][0:N-1];

    generate
        for (r = 0; r < N; r = r + 1) begin : ROW_IN
            assign act_h[r][0] = act_row_in[r*ACT_WIDTH +: ACT_WIDTH];
        end
        for (c = 0; c < N; c = c + 1) begin : COL_IN
            assign psum_v[0][c]   = {PSUM_WIDTH{1'b0}};
            assign weight_v[0][c] = weight_col_in[c*ACT_WIDTH +: ACT_WIDTH];
            assign psum_col_out[c*PSUM_WIDTH +: PSUM_WIDTH] = psum_v[N][c];
        end

        for (r = 0; r < N; r = r + 1) begin : GRID_ROW
            for (c = 0; c < N; c = c + 1) begin : GRID_COL
                pe #(.ACT_WIDTH(ACT_WIDTH), .PSUM_WIDTH(PSUM_WIDTH)) u_pe (
                    .clk(clk), .rst(rst), .pipe_en(pipe_en), .weight_load(weight_load),
                    .weight_shift_in(weight_v[r][c]), .weight_shift_out(weight_v[r+1][c]),
                    .west_act_in(act_h[r][c]),         .east_act_out(act_h[r][c+1]),
                    .north_psum_in(psum_v[r][c]),      .south_psum_out(psum_v[r+1][c])
                );
            end
        end
    endgenerate
endmodule
