//------------------------------------------------------------------------------
// Smart Vending Machine Controller - Top Level
// Instantiates: 9 debouncers (coins 1/5/10/50, 4 product-select bits, confirm),
// the price ROM, the stock RAM, the main FSM controller, the greedy change
// calculator and two Binary-to-BCD converters (inserted amount + change).
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module vending_machine_top #(
    parameter DATA_WIDTH      = 16,
    parameter NUM_ITEMS       = 16,
    parameter ADDR_W          = 4,
    parameter STOCK_WIDTH     = 8,
    parameter DEBOUNCE_WIDTH  = 20,
    parameter DEFAULT_STOCK   = 5,
    parameter OUT_OF_STOCK_IDX= 3
)(
    input  wire                   clk,
    input  wire                   rst_n,
    input  wire                   btn_1,
    input  wire                   btn_5,
    input  wire                   btn_10,
    input  wire                   btn_50,
    input  wire [3:0]             product_sel,
    input  wire                   btn_confirm,
    output wire [DATA_WIDTH-1:0]  inserted_amount,
    output wire [DATA_WIDTH-1:0]  price,
    output wire [STOCK_WIDTH-1:0] stock,
    output wire [ADDR_W-1:0]      sel_addr,
    output wire                   dispense,
    output wire [ADDR_W-1:0]      dispensed_product,
    output wire                   out_of_stock,
    output wire                   insufficient_funds,
    output wire                   change_valid,
    output wire [DATA_WIDTH-1:0]  change_total,
    output wire [DATA_WIDTH-1:0]  coin_out_50,
    output wire [DATA_WIDTH-1:0]  coin_out_10,
    output wire [DATA_WIDTH-1:0]  coin_out_5,
    output wire [DATA_WIDTH-1:0]  coin_out_1,
    output wire [19:0]            bcd_inserted,
    output wire [19:0]            bcd_change
);

    wire p_1, p_5, p_10, p_50;
    wire [3:0] product_deb;
    wire confirm_pulse;

    wire [DATA_WIDTH-1:0]  price_w;
    wire [STOCK_WIDTH-1:0] stock_w;
    wire                   stock_dec_w;
    wire [DATA_WIDTH-1:0]  change_w;
    wire [DATA_WIDTH-1:0]  inserted_w;

    // ---- Coin button debouncers (1, 5, 10, 50 bani) ----
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_1  (.clk(clk), .rst_n(rst_n), .btn_in(btn_1),  .debounced(),      .btn_pulse(p_1));
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_5  (.clk(clk), .rst_n(rst_n), .btn_in(btn_5),  .debounced(),      .btn_pulse(p_5));
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_10 (.clk(clk), .rst_n(rst_n), .btn_in(btn_10), .debounced(),      .btn_pulse(p_10));
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_50 (.clk(clk), .rst_n(rst_n), .btn_in(btn_50), .debounced(),      .btn_pulse(p_50));

    // ---- 4-bit product selection debouncers ----
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_p0 (.clk(clk), .rst_n(rst_n), .btn_in(product_sel[0]), .debounced(product_deb[0]), .btn_pulse());
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_p1 (.clk(clk), .rst_n(rst_n), .btn_in(product_sel[1]), .debounced(product_deb[1]), .btn_pulse());
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_p2 (.clk(clk), .rst_n(rst_n), .btn_in(product_sel[2]), .debounced(product_deb[2]), .btn_pulse());
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_p3 (.clk(clk), .rst_n(rst_n), .btn_in(product_sel[3]), .debounced(product_deb[3]), .btn_pulse());

    // ---- Confirm / buy button debouncer ----
    debouncer #(.CNT_WIDTH(DEBOUNCE_WIDTH)) u_db_confirm (.clk(clk), .rst_n(rst_n), .btn_in(btn_confirm), .debounced(), .btn_pulse(confirm_pulse));

    // ---- Storage: price ROM + stock RAM ----
    price_rom #(.DATA_WIDTH(DATA_WIDTH), .ADDR_W(ADDR_W)) u_rom (
        .addr(sel_addr),
        .dout(price_w)
    );
    assign price = price_w;

    stock_ram #(.NUM_ITEMS(NUM_ITEMS), .ADDR_W(ADDR_W), .STOCK_WIDTH(STOCK_WIDTH),
                .DEFAULT_STOCK(DEFAULT_STOCK), .OUT_OF_STOCK_IDX(OUT_OF_STOCK_IDX)) u_ram (
        .clk(clk),
        .dec_en(stock_dec_w),
        .addr(sel_addr),
        .dout(stock_w)
    );
    assign stock = stock_w;

    // ---- Main controller FSM ----
    main_controller #(.DATA_WIDTH(DATA_WIDTH), .ADDR_W(ADDR_W), .STOCK_WIDTH(STOCK_WIDTH)) u_ctrl (
        .clk(clk),
        .rst_n(rst_n),
        .coin_1(p_1),
        .coin_5(p_5),
        .coin_10(p_10),
        .coin_50(p_50),
        .btn_confirm(confirm_pulse),
        .product_sel(product_deb),
        .price(price_w),
        .stock(stock_w),
        .sel_addr(sel_addr),
        .stock_dec(stock_dec_w),
        .dispense(dispense),
        .out_of_stock(out_of_stock),
        .insufficient_funds(insufficient_funds),
        .inserted_amount(inserted_w),
        .change_amount(change_w),
        .change_valid(change_valid)
    );
    assign inserted_amount = inserted_w;
    assign dispensed_product = sel_addr;

    // ---- Greedy change calculator ----
    change_calculator #(.DATA_WIDTH(DATA_WIDTH)) u_change (
        .change_in(change_w),
        .coin_out_50(coin_out_50),
        .coin_out_10(coin_out_10),
        .coin_out_5(coin_out_5),
        .coin_out_1(coin_out_1)
    );
    assign change_total = change_w;

    // ---- Binary to BCD (Double Dabble) for display ----
    bcd_converter #(.DATA_WIDTH(DATA_WIDTH), .BCD_DIGITS(5)) u_bcd_ins (
        .binary_in(inserted_w),
        .bcd_out(bcd_inserted)
    );

    bcd_converter #(.DATA_WIDTH(DATA_WIDTH), .BCD_DIGITS(5)) u_bcd_chg (
        .binary_in(change_w),
        .bcd_out(bcd_change)
    );

endmodule
