//------------------------------------------------------------------------------
// Main Controller - FSM
// States: IDLE, COIN_INSERT, CHECK_FUNDS_AND_STOCK, DISPENSE, RETURN_CHANGE.
//  - Counts the inserted coins on clock pulses (accumulator saturated at
//    16'hFFFF so a 16-bit overflow can never occur).
//  - Denies the transaction when the selected product stock is 0, regardless
//    of the inserted amount (the whole amount is returned).
//  - change = inserted - price is a 2's complement subtraction; it is only
//    performed after CHECK verified inserted >= price, so it stays in range.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module main_controller #(
    parameter DATA_WIDTH  = 16,
    parameter ADDR_W      = 4,
    parameter STOCK_WIDTH = 8
)(
    input  wire                       clk,
    input  wire                       rst_n,
    input  wire                       coin_1,
    input  wire                       coin_5,
    input  wire                       coin_10,
    input  wire                       coin_50,
    input  wire                       btn_confirm,
    input  wire [ADDR_W-1:0]          product_sel,
    input  wire [DATA_WIDTH-1:0]      price,
    input  wire [STOCK_WIDTH-1:0]     stock,
    output reg  [ADDR_W-1:0]          sel_addr,
    output reg                        stock_dec,
    output reg                        dispense,
    output reg                        out_of_stock,
    output reg                        insufficient_funds,
    output wire [DATA_WIDTH-1:0]      inserted_amount,
    output reg  [DATA_WIDTH-1:0]      change_amount,
    output reg                        change_valid
);

    localparam COIN_1  = 16'd1;
    localparam COIN_5  = 16'd5;
    localparam COIN_10 = 16'd10;
    localparam COIN_50 = 16'd50;

    localparam [2:0] IDLE          = 3'd0,
                     COIN_INSERT   = 3'd1,
                     CHECK         = 3'd2,
                     DISPENSE      = 3'd3,
                     RETURN_CHANGE = 3'd4;

    reg [2:0]            state, next_state;
    reg [DATA_WIDTH-1:0] inserted;

    wire any_coin = coin_1 | coin_5 | coin_10 | coin_50;

    assign inserted_amount = inserted;

    // Saturated coin accumulation (guards against 16-bit overflow)
    reg [DATA_WIDTH-1:0] inserted_next;
    always @(*) begin
        if      (coin_1)  inserted_next = inserted + COIN_1;
        else if (coin_5)  inserted_next = inserted + COIN_5;
        else if (coin_10) inserted_next = inserted + COIN_10;
        else if (coin_50) inserted_next = inserted + COIN_50;
        else              inserted_next = inserted;
        if (inserted_next < inserted)             // overflow detected
            inserted_next = {DATA_WIDTH{1'b1}};   // saturate
    end

    // Next-state logic
    always @(*) begin
        next_state = state;
        case (state)
            IDLE:
                if (any_coin) next_state = COIN_INSERT;
            COIN_INSERT:
                if (btn_confirm) next_state = CHECK;
            CHECK:
                if (stock == 0)            next_state = RETURN_CHANGE;
                else if (inserted < price) next_state = COIN_INSERT;
                else                       next_state = DISPENSE;
            DISPENSE:
                next_state = RETURN_CHANGE;
            RETURN_CHANGE:
                next_state = IDLE;
            default: next_state = IDLE;
        endcase
    end

    // Registered behaviour
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state              <= IDLE;
            inserted           <= {DATA_WIDTH{1'b0}};
            sel_addr           <= {ADDR_W{1'b0}};
            stock_dec          <= 1'b0;
            dispense           <= 1'b0;
            out_of_stock       <= 1'b0;
            insufficient_funds <= 1'b0;
            change_amount      <= {DATA_WIDTH{1'b0}};
            change_valid       <= 1'b0;
        end else begin
            state              <= next_state;
            stock_dec          <= 1'b0;
            dispense           <= 1'b0;
            change_valid       <= 1'b0;
            out_of_stock       <= 1'b0;
            insufficient_funds <= 1'b0;

            case (state)
                IDLE: begin
                    if (any_coin) inserted <= inserted_next;
                    else          inserted <= {DATA_WIDTH{1'b0}};
                    change_amount <= {DATA_WIDTH{1'b0}};
                end
                COIN_INSERT: begin
                    inserted <= inserted_next;
                    if (btn_confirm)
                        sel_addr <= product_sel;
                end
                CHECK: begin
                    if (stock == 0) begin
                        out_of_stock  <= 1'b1;
                        change_amount <= inserted;         // return everything
                    end else if (inserted < price) begin
                        insufficient_funds <= 1'b1;        // allow more coins
                    end
                end
                DISPENSE: begin
                    dispense      <= 1'b1;
                    stock_dec     <= 1'b1;
                    change_amount <= inserted - price;     // 2's complement subtraction
                end
                RETURN_CHANGE: begin
                    change_valid <= 1'b1;
                    inserted     <= {DATA_WIDTH{1'b0}};
                end
                default: begin
                    inserted <= {DATA_WIDTH{1'b0}};
                end
            endcase
        end
    end
endmodule
