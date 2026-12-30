//------------------------------------------------------------------------------
// Change Calculator (Greedy Algorithm)
// Computes the exact number of coins of each denomination (50, 10, 5, 1 bani)
// the machine must return so that their sum matches 'change_in'.
// Fully combinational; the divisions are by constant integers, hence
// synthesizable.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module change_calculator #(
    parameter DATA_WIDTH = 16
)(
    input  wire [DATA_WIDTH-1:0] change_in,
    output wire [DATA_WIDTH-1:0] coin_out_50,
    output wire [DATA_WIDTH-1:0] coin_out_10,
    output wire [DATA_WIDTH-1:0] coin_out_5,
    output wire [DATA_WIDTH-1:0] coin_out_1
);
    wire [DATA_WIDTH-1:0] rem1 = change_in % 16'd50;
    wire [DATA_WIDTH-1:0] rem2 = rem1 % 16'd10;
    wire [DATA_WIDTH-1:0] rem3 = rem2 % 16'd5;

    assign coin_out_50 = change_in / 16'd50;
    assign coin_out_10 = rem1 / 16'd10;
    assign coin_out_5  = rem2 / 16'd5;
    assign coin_out_1  = rem3;
endmodule
