//------------------------------------------------------------------------------
// Stock RAM
// Register array holding the current stock quantity of each product.
// A synchronous decrement (dec_en) is applied when a product is dispensed.
// The read is combinational so the controller can check the stock at once.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module stock_ram #(
    parameter NUM_ITEMS        = 16,
    parameter ADDR_W           = $clog2(NUM_ITEMS),
    parameter STOCK_WIDTH      = 8,
    parameter DEFAULT_STOCK    = 5,
    parameter OUT_OF_STOCK_IDX = 3
)(
    input  wire                   clk,
    input  wire                   dec_en,
    input  wire [ADDR_W-1:0]      addr,
    output reg  [STOCK_WIDTH-1:0] dout
);
    reg [STOCK_WIDTH-1:0] mem [0:NUM_ITEMS-1];

    integer k;
    initial begin
        for (k = 0; k < NUM_ITEMS; k = k + 1)
            mem[k] = DEFAULT_STOCK[STOCK_WIDTH-1:0];
        mem[OUT_OF_STOCK_IDX] = {STOCK_WIDTH{1'b0}};
    end

    always @(posedge clk) begin
        if (dec_en)
            mem[addr] <= mem[addr] - 1'b1;
    end

    assign dout = mem[addr];
endmodule
