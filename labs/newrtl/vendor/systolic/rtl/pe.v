`timescale 1ns / 1ps

// One processing element of the weight-stationary systolic array.
//
// Two phases, selected by `weight_load`:
//
//   weight_load=1 (weight-load phase): every cycle, this PE captures
//   weight_shift_in into its local weight register AND forwards the
//   same value to weight_shift_out (south), acting as a 1-deep shift
//   register stage in a vertical chain. See docs/architecture.md for
//   why the controller must present rows in reverse order for this to
//   land the correct weight in each PE -- it's a real, non-obvious
//   consequence of "every PE re-latches every cycle, chain stops after
//   exactly N cycles" and is worth reading before wiring the array.
//
//   weight_load=0 (streaming phase): standard systolic MAC. Multiplies
//   west_act_in by the stationary weight, adds the partial sum arriving
//   from the north, and registers both the activation (forwarded east)
//   and the updated partial sum (forwarded south) for next cycle.
//
// `pipe_en` is a clock-enable, not clock gating: when low, every
// register in this PE holds its current value. This is how the whole
// array stalls uniformly under backpressure -- see docs/architecture.md
// for why a single global enable was chosen over per-stage skid buffers.
//
// Widths: ACT_WIDTH=16 is Q8.8 (activations and the stationary weight).
// PSUM_WIDTH=34 is Q18.16 -- 2 extra integer bits over the exact 32-bit
// (Q16.16) product, enough headroom that summing 4 full-range products
// (this array's column depth) cannot overflow. No saturation inside the
// array; quantization back to Q8.8 with rounding and saturation happens
// once, at the array's south edge, in systolic_array.v.
module pe #(
    parameter ACT_WIDTH  = 16,
    parameter PSUM_WIDTH = 34
) (
    input  wire                        clk,
    input  wire                        rst,
    input  wire                        pipe_en,
    input  wire                        weight_load,

    input  wire signed [ACT_WIDTH-1:0] weight_shift_in,
    output reg  signed [ACT_WIDTH-1:0] weight_shift_out,

    input  wire signed [ACT_WIDTH-1:0]  west_act_in,
    output reg  signed [ACT_WIDTH-1:0]  east_act_out,

    input  wire signed [PSUM_WIDTH-1:0] north_psum_in,
    output reg  signed [PSUM_WIDTH-1:0] south_psum_out
);
    reg signed [ACT_WIDTH-1:0] weight_reg;

    always @(posedge clk) begin
        if (rst) begin
            weight_reg       <= {ACT_WIDTH{1'b0}};
            weight_shift_out <= {ACT_WIDTH{1'b0}};
            east_act_out     <= {ACT_WIDTH{1'b0}};
            south_psum_out   <= {PSUM_WIDTH{1'b0}};
        end else if (pipe_en) begin
            if (weight_load) begin
                weight_reg       <= weight_shift_in;
                weight_shift_out <= weight_shift_in;
            end else begin
                east_act_out   <= west_act_in;
                south_psum_out <= north_psum_in +
                                   ($signed(west_act_in) * $signed(weight_reg));
            end
        end
    end
endmodule
