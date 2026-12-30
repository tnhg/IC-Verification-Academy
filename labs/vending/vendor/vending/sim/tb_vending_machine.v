//------------------------------------------------------------------------------
// Testbench - Smart Vending Machine Controller
// Scenarios:
//   1.  Successful purchase with complex change (product 13, price 65,
//       150 inserted -> change 85 = 1x50 + 3x10 + 1x5).
//   1b. Repeated purchase -> stock decremented again.
//   2.  Insufficient funds -> extra coin accepted -> purchase completes.
//   3.  Purchase denied because the selected product stock is 0 (product 3);
//       the full amount (200 = 4x50) is returned.
//   4.  Exact payment -> zero change.
//   5.  Standalone Double-Dabble BCD converter unit tests.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module tb_vending_machine;

    localparam DATA_WIDTH     = 16;
    localparam NUM_ITEMS      = 16;
    localparam DEBOUNCE_WIDTH = 2;      // 2^2 = 4 cycles debounce, fast sim
    localparam PERIOD         = 10;     // 10 ns clock period

    reg                  clk       = 0;
    reg                  rst_n     = 0;
    reg                  btn_1     = 0;
    reg                  btn_5     = 0;
    reg                  btn_10    = 0;
    reg                  btn_50    = 0;
    reg  [3:0]           product_sel = 4'd0;
    reg                  btn_confirm = 0;

    wire [DATA_WIDTH-1:0] inserted_amount;
    wire [DATA_WIDTH-1:0] price;
    wire [7:0]            stock;
    wire [3:0]            sel_addr;
    wire                  dispense;
    wire [3:0]            dispensed_product;
    wire                  out_of_stock;
    wire                  insufficient_funds;
    wire                  change_valid;
    wire [DATA_WIDTH-1:0] change_total;
    wire [DATA_WIDTH-1:0] coin_out_50, coin_out_10, coin_out_5, coin_out_1;
    wire [19:0]           bcd_inserted;
    wire [19:0]           bcd_change;

    integer tests  = 0;
    integer errors = 0;

    vending_machine_top #(
        .DATA_WIDTH(DATA_WIDTH),
        .NUM_ITEMS(NUM_ITEMS),
        .DEBOUNCE_WIDTH(DEBOUNCE_WIDTH),
        .DEFAULT_STOCK(5),
        .OUT_OF_STOCK_IDX(3)
    ) dut (
        .clk(clk), .rst_n(rst_n),
        .btn_1(btn_1), .btn_5(btn_5), .btn_10(btn_10), .btn_50(btn_50),
        .product_sel(product_sel), .btn_confirm(btn_confirm),
        .inserted_amount(inserted_amount),
        .price(price), .stock(stock), .sel_addr(sel_addr),
        .dispense(dispense), .dispensed_product(dispensed_product),
        .out_of_stock(out_of_stock), .insufficient_funds(insufficient_funds),
        .change_valid(change_valid), .change_total(change_total),
        .coin_out_50(coin_out_50), .coin_out_10(coin_out_10),
        .coin_out_5(coin_out_5), .coin_out_1(coin_out_1),
        .bcd_inserted(bcd_inserted), .bcd_change(bcd_change)
    );

    // Standalone BCD converter used for the unit tests
    reg [15:0]  bin_in;
    wire [19:0] bcd_out;
    bcd_converter #(.DATA_WIDTH(16), .BCD_DIGITS(5)) u_bcd_test (
        .binary_in(bin_in), .bcd_out(bcd_out)
    );

    always #(PERIOD/2) clk = ~clk;

    initial begin
        $dumpfile("tb_vending_machine.vcd");
        $dumpvars(0, tb_vending_machine);
    end

    // --------------------------- Tasks ---------------------------
    task check(input integer id, input cond);
        begin
            tests = tests + 1;
            if (cond) $display("PASS [%0d]", id);
            else begin
                errors = errors + 1;
                $display("FAIL [%0d]", id);
            end
        end
    endtask

    task wait_edge(input integer n);
        repeat (n) @(posedge clk);
    endtask

    // 'which' selects the button: 1/5/10/50 -> coin buttons, else confirm.
    task hold_press(input integer which);
        begin
            case (which)
                1:   btn_1   = 1'b1;
                5:   btn_5   = 1'b1;
                10:  btn_10  = 1'b1;
                50:  btn_50  = 1'b1;
                default: btn_confirm = 1'b1;
            endcase
            wait_edge(12);           // hold longer than the debounce window
            btn_1 = 1'b0; btn_5 = 1'b0; btn_10 = 1'b0; btn_50 = 1'b0; btn_confirm = 1'b0;
            wait_edge(12);
        end
    endtask

    task insert_coins(input integer val);
        begin
            while (val >= 50) begin hold_press(50); val = val - 50; end
            while (val >= 10) begin hold_press(10); val = val - 10; end
            while (val >= 5)  begin hold_press(5);  val = val - 5;  end
            while (val >= 1)  begin hold_press(1);  val = val - 1;  end
        end
    endtask

    // Press confirm while sampling each clock edge until one of the FSM
    // result flags (dispense / out_of_stock / insufficient_funds) appears.
    task press_confirm(input integer timeout);
        integer i;
        begin
            btn_confirm = 1'b1;
            i = 0;
            while (!dispense && !out_of_stock && !insufficient_funds && i < timeout) begin
                @(posedge clk);
                i = i + 1;
            end
            btn_confirm = 1'b0;
        end
    endtask

    task wait_for_change_valid(input integer timeout);
        integer i;
        begin
            i = 0;
            while (!change_valid && i < timeout) begin
                @(posedge clk);
                i = i + 1;
            end
        end
    endtask

    task test_bcd(input [15:0] bin, input [19:0] expected, input integer id);
        begin
            bin_in = bin;
            #1;
            tests = tests + 1;
            if (bcd_out === expected)
                $display("PASS [%0d] BCD %0d", id, bin);
            else begin
                errors = errors + 1;
                $display("FAIL [%0d] BCD %0d: got %h expected %h", id, bin, bcd_out, expected);
            end
        end
    endtask

    // --------------------------- Main flow ---------------------------
    initial begin
        rst_n = 0;
        repeat (5) @(posedge clk);
        rst_n = 1;
        repeat (5) @(posedge clk);

        // =================================================================
        // TEST 1: Successful purchase, complex change.
        // Product 13 -> price 65. Insert 150 (3x50). Change = 85 = 1x50+3x10+1x5.
        // =================================================================
        $display("=== TEST 1: successful purchase, complex change (product 13) ===");
        product_sel = 4'd13;
        insert_coins(150);
        check(101, inserted_amount == 16'd150);
        check(102, bcd_inserted == 20'h00150);
        press_confirm(200);
        check(103, dispense);
        check(104, dispensed_product == 4'd13);
        wait_for_change_valid(10);
        check(105, change_valid);
        check(106, change_total == 16'd85);
        check(107, coin_out_50 == 16'd1);
        check(108, coin_out_10 == 16'd3);
        check(109, coin_out_5  == 16'd1);
        check(110, coin_out_1  == 16'd0);
        check(111, bcd_change == 20'h00085);
        check(112, stock == 8'd4);
        wait_edge(10);
        check(113, inserted_amount == 16'd0);

        // =================================================================
        // TEST 1b: Buy product 13 again -> stock 3, change = 35.
        // =================================================================
        $display("=== TEST 1b: repeated purchase (product 13) ===");
        insert_coins(100);
        press_confirm(200);
        check(121, dispense);
        wait_for_change_valid(10);
        check(122, change_total == 16'd35);
        check(123, coin_out_10 == 16'd3);
        check(124, coin_out_5  == 16'd1);
        check(125, coin_out_50 == 16'd0);
        check(126, stock == 8'd3);
        wait_edge(10);

        // =================================================================
        // TEST 2: Insufficient funds, then complete the purchase.
        // Product 0 -> price 50. Insert 10 -> insufficient.
        // Add 50 (total 60) -> change = 10.
        // =================================================================
        $display("=== TEST 2: insufficient funds, then purchase (product 0) ===");
        product_sel = 4'd0;
        insert_coins(10);
        press_confirm(200);
        check(201, insufficient_funds);
        wait_edge(5);
        insert_coins(50);
        check(202, inserted_amount == 16'd60);
        press_confirm(200);
        check(203, dispense);
        wait_for_change_valid(10);
        check(204, change_total == 16'd10);
        check(205, coin_out_10 == 16'd1);
        check(206, coin_out_50 == 16'd0);
        check(207, coin_out_5  == 16'd0);
        check(208, coin_out_1  == 16'd0);
        wait_edge(10);
        check(209, inserted_amount == 16'd0);

        // =================================================================
        // TEST 3: Denied purchase, out of stock (product 3).
        // Insert 200 -> whole amount returned (4x50).
        // =================================================================
        $display("=== TEST 3: denied purchase, out of stock (product 3) ===");
        product_sel = 4'd3;
        insert_coins(200);
        check(301, inserted_amount == 16'd200);
        press_confirm(200);
        check(302, out_of_stock);
        wait_for_change_valid(10);
        check(303, change_valid);
        check(304, change_total == 16'd200);
        check(305, coin_out_50 == 16'd4);
        check(306, coin_out_10 == 16'd0);
        check(307, coin_out_5  == 16'd0);
        check(308, coin_out_1  == 16'd0);
        check(309, stock == 8'd0);
        wait_edge(10);
        check(310, inserted_amount == 16'd0);

        // =================================================================
        // TEST 4: Exact payment -> zero change (product 0, price 50).
        // =================================================================
        $display("=== TEST 4: exact payment, no change (product 0) ===");
        product_sel = 4'd0;
        insert_coins(50);
        press_confirm(200);
        check(401, dispense);
        wait_for_change_valid(10);
        check(402, change_total == 16'd0);
        check(403, coin_out_50 == 16'd0);
        check(404, coin_out_10 == 16'd0);
        check(405, coin_out_5  == 16'd0);
        check(406, coin_out_1  == 16'd0);
        wait_edge(10);

        // =================================================================
        // TEST 5: Double-Dabble BCD converter unit tests.
        // =================================================================
        $display("=== TEST 5: BCD converter unit tests ===");
        test_bcd(16'd0,     20'h00000, 501);
        test_bcd(16'd1,     20'h00001, 502);
        test_bcd(16'd9,     20'h00009, 503);
        test_bcd(16'd10,    20'h00010, 504);
        test_bcd(16'd99,    20'h00099, 505);
        test_bcd(16'd100,   20'h00100, 506);
        test_bcd(16'd255,   20'h00255, 507);
        test_bcd(16'd999,   20'h00999, 508);
        test_bcd(16'd1000,  20'h01000, 509);
        test_bcd(16'd1234,  20'h01234, 510);
        test_bcd(16'd9999,  20'h09999, 511);
        test_bcd(16'd65535, 20'h65535, 512);

        // -----------------------------------------------------------------
        $display("----------------------------------------------------------");
        $display("RESULT: %0d tests, %0d errors", tests, errors);
        if (errors == 0)
            $display("ALL TESTS PASSED");
        else
            $display("SOME TESTS FAILED");
        $finish;
    end
endmodule
