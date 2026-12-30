//------------------------------------------------------------------------------
// Binary to BCD Converter - Double Dabble (shift and add-3) algorithm.
// The conversion loop is fully unrolled with generate statements, so the
// module is combinational and synthesizable.
// DATA_WIDTH-bit binary input  -> BCD_DIGITS BCD digits on the output.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module bcd_converter #(
    parameter DATA_WIDTH = 16,
    parameter BCD_DIGITS = 5
)(
    input  wire [DATA_WIDTH-1:0]   binary_in,
    output wire [4*BCD_DIGITS-1:0] bcd_out
);
    localparam REG_W = 4*BCD_DIGITS + DATA_WIDTH;

    wire [REG_W-1:0] stage [0:DATA_WIDTH];

    assign stage[0] = binary_in;   // binary placed in the low bits

    genvar i, j;
    generate
        for (i = 0; i < DATA_WIDTH; i = i + 1) begin : DABBLE_STEP
            wire [REG_W-1:0] after_add3;

            for (j = 0; j < BCD_DIGITS; j = j + 1) begin : ADD3
                assign after_add3[DATA_WIDTH + j*4 +: 4] =
                    (stage[i][DATA_WIDTH + j*4 +: 4] >= 4'd5) ?
                    (stage[i][DATA_WIDTH + j*4 +: 4] + 4'd3) :
                     stage[i][DATA_WIDTH + j*4 +: 4];
            end

            assign after_add3[DATA_WIDTH-1:0] = stage[i][DATA_WIDTH-1:0];
            assign stage[i+1] = after_add3 << 1;
        end
    endgenerate

    assign bcd_out = stage[DATA_WIDTH][REG_W-1 : DATA_WIDTH];
endmodule
