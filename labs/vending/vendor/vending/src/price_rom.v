//------------------------------------------------------------------------------
// Price ROM
// Stores the 16-bit price (in bani) of every one of the 16 products.
// Combinational read; prices are declared explicitly, no arithmetic formula
// is used to derive them.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module price_rom #(
    parameter DATA_WIDTH = 16,
    parameter ADDR_W     = 4
)(
    input  wire [ADDR_W-1:0] addr,
    output reg  [DATA_WIDTH-1:0] dout
);
    always @(*) begin
        case (addr)
            4'd0 : dout = 16'd50;
            4'd1 : dout = 16'd100;
            4'd2 : dout = 16'd150;
            4'd3 : dout = 16'd200;
            4'd4 : dout = 16'd250;
            4'd5 : dout = 16'd300;
            4'd6 : dout = 16'd75;
            4'd7 : dout = 16'd125;
            4'd8 : dout = 16'd45;
            4'd9 : dout = 16'd180;
            4'd10: dout = 16'd220;
            4'd11: dout = 16'd310;
            4'd12: dout = 16'd90;
            4'd13: dout = 16'd65;
            4'd14: dout = 16'd135;
            4'd15: dout = 16'd500;
            default : dout = {DATA_WIDTH{1'b0}};
        endcase
    end
endmodule
