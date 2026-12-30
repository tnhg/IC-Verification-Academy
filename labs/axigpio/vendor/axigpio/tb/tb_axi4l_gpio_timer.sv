`timescale 1ns / 1ps

module tb_axi4l_gpio_timer;

    localparam integer ADDR_WIDTH = 8;
    localparam integer GPIO_WIDTH = 16;
    localparam [GPIO_WIDTH-1:0] GPIO_MASK = {GPIO_WIDTH{1'b1}};

    // AXI response codes
    localparam [1:0] RESP_OKAY   = 2'b00;
    localparam [1:0] RESP_SLVERR = 2'b10;

    // Register offsets
    localparam [ADDR_WIDTH-1:0] ADDR_ID            = 8'h00;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_DATA_OUT = 8'h04;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_DATA_IN  = 8'h08;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_DIR      = 8'h0C;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_OUT_SET  = 8'h10;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_OUT_CLR  = 8'h14;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_OUT_TGL  = 8'h18;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_INT_EN   = 8'h1C;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_INT_TYPE = 8'h20;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_INT_POL  = 8'h24;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_INT_BOTH = 8'h28;
    localparam [ADDR_WIDTH-1:0] ADDR_GPIO_INT_STS  = 8'h2C;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_CTRL      = 8'h30;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_PRESCALE  = 8'h34;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_LOAD      = 8'h38;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_COUNT     = 8'h3C;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_CMP       = 8'h40;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_INT_STS   = 8'h44;
    localparam [ADDR_WIDTH-1:0] ADDR_TMR_INT_EN    = 8'h48;
    localparam [ADDR_WIDTH-1:0] ADDR_IRQ_SUMMARY   = 8'h4C;

    localparam [31:0] EXPECTED_ID = 32'h4754_0100;

    // Clock & reset
    logic aclk = 1'b0;
    logic aresetn = 1'b0;
    always #5 aclk = ~aclk; // 100 MHz

    // AXI4-Lite signals
    logic [ADDR_WIDTH-1:0] awaddr;
    logic [2:0]            awprot;
    logic                  awvalid;
    logic                  awready;

    logic [31:0]           wdata;
    logic [3:0]            wstrb;
    logic                  wvalid;
    logic                  wready;

    logic [1:0]            bresp;
    logic                  bvalid;
    logic                  bready;

    logic [ADDR_WIDTH-1:0] araddr;
    logic [2:0]            arprot;
    logic                  arvalid;
    logic                  arready;

    logic [31:0]           rdata;
    logic [1:0]            rresp;
    logic                  rvalid;
    logic                  rready;

    // Peripheral I/O
    logic [GPIO_WIDTH-1:0] gpio_in;
    logic [GPIO_WIDTH-1:0] gpio_out;
    logic [GPIO_WIDTH-1:0] gpio_oe;
    logic                  timer_pwm;
    logic                  gpio_irq;
    logic                  timer_irq;
    logic                  irq;

    integer chk_errors;
    integer fail_count = 0;
    integer pass_count = 0;

    // DUT
    axi4l_gpio_timer #(
        .ADDR_WIDTH (ADDR_WIDTH),
        .GPIO_WIDTH (GPIO_WIDTH)
    ) dut (
        .aclk          (aclk),
        .aresetn       (aresetn),
        .s_axi_awaddr  (awaddr),
        .s_axi_awprot  (awprot),
        .s_axi_awvalid (awvalid),
        .s_axi_awready (awready),
        .s_axi_wdata   (wdata),
        .s_axi_wstrb   (wstrb),
        .s_axi_wvalid  (wvalid),
        .s_axi_wready  (wready),
        .s_axi_bresp   (bresp),
        .s_axi_bvalid  (bvalid),
        .s_axi_bready  (bready),
        .s_axi_araddr  (araddr),
        .s_axi_arprot  (arprot),
        .s_axi_arvalid (arvalid),
        .s_axi_arready (arready),
        .s_axi_rdata   (rdata),
        .s_axi_rresp   (rresp),
        .s_axi_rvalid  (rvalid),
        .s_axi_rready  (rready),
        .gpio_in       (gpio_in),
        .gpio_out      (gpio_out),
        .gpio_oe       (gpio_oe),
        .timer_pwm     (timer_pwm),
        .gpio_irq      (gpio_irq),
        .timer_irq     (timer_irq),
        .irq           (irq)
    );

    // Protocol checker
    axi4l_protocol_checker #(
        .ADDR_WIDTH (ADDR_WIDTH)
    ) u_chk (
        .aclk        (aclk),
        .aresetn     (aresetn),
        .awaddr      (awaddr),
        .awprot      (awprot),
        .awvalid     (awvalid),
        .awready     (awready),
        .wdata       (wdata),
        .wstrb       (wstrb),
        .wvalid      (wvalid),
        .wready      (wready),
        .bresp       (bresp),
        .bvalid      (bvalid),
        .bready      (bready),
        .araddr      (araddr),
        .arprot      (arprot),
        .arvalid     (arvalid),
        .arready     (arready),
        .rdata       (rdata),
        .rresp       (rresp),
        .rvalid      (rvalid),
        .rready      (rready),
        .error_count (chk_errors)
    );

    // Optional VCD dump (+VCD)
    initial begin
        if ($test$plusargs("VCD")) begin
            $dumpfile("build/tb_axi4l_gpio_timer.vcd");
            $dumpvars(0, tb_axi4l_gpio_timer);
        end
    end

    // -------------------------------------------------------------------------
    // Helper check macros/tasks
    // -------------------------------------------------------------------------
    task automatic check_eq32(
        input string       label,
        input logic [31:0] actual,
        input logic [31:0] expected
    );
        if (actual !== expected) begin
            $display("[FAIL] %s: got 0x%08h, expected 0x%08h (t=%0t)", label, actual, expected, $time);
            fail_count = fail_count + 1;
        end else begin
            pass_count = pass_count + 1;
        end
    endtask

    task automatic check_eq1(
        input string label,
        input logic  actual,
        input logic  expected
    );
        if (actual !== expected) begin
            $display("[FAIL] %s: got %b, expected %b (t=%0t)", label, actual, expected, $time);
            fail_count = fail_count + 1;
        end else begin
            pass_count = pass_count + 1;
        end
    endtask

    task automatic check_resp(
        input string      label,
        input logic [1:0] actual,
        input logic [1:0] expected
    );
        if (actual !== expected) begin
            $display("[FAIL] %s resp: got %b, expected %b (t=%0t)", label, actual, expected, $time);
            fail_count = fail_count + 1;
        end else begin
            pass_count = pass_count + 1;
        end
    endtask

    // -------------------------------------------------------------------------
    // AXI4-Lite Master BFM Tasks
    //   aw_delay  : cycles after start before asserting awvalid
    //   w_delay   : cycles after start before asserting wvalid
    //   b_delay   : cycles bready stays low after bvalid asserts
    //   r_delay   : cycles rready stays low after rvalid asserts
    // -------------------------------------------------------------------------
    task automatic reset_dut(input integer cycles);
        awaddr  <= '0;
        awprot  <= 3'b000;
        awvalid <= 1'b0;
        wdata   <= 32'd0;
        wstrb   <= 4'h0;
        wvalid  <= 1'b0;
        bready  <= 1'b0;
        araddr  <= '0;
        arprot  <= 3'b000;
        arvalid <= 1'b0;
        rready  <= 1'b0;
        gpio_in <= '0;
        aresetn <= 1'b0;
        repeat (cycles) @(posedge aclk);
        aresetn <= 1'b1;
        @(posedge aclk);
    endtask

    task automatic axi_write_ex(
        input  logic [ADDR_WIDTH-1:0] addr,
        input  logic [31:0]           data,
        input  logic [3:0]            strb,
        input  integer                aw_delay,
        input  integer                w_delay,
        input  integer                b_delay,
        output logic [1:0]            resp
    );
        integer cyc;
        bit aw_done, w_done, b_done;
        integer b_wait;

        aw_done = 1'b0;
        w_done  = 1'b0;
        b_done  = 1'b0;
        cyc     = 0;
        b_wait  = 0;

        bready <= (b_delay == 0);

        while (!b_done) begin
            // Drive AW channel
            if (!aw_done && (cyc >= aw_delay) && !awvalid) begin
                awaddr  <= addr;
                awprot  <= 3'b000;
                awvalid <= 1'b1;
            end
            // Drive W channel
            if (!w_done && (cyc >= w_delay) && !wvalid) begin
                wdata  <= data;
                wstrb  <= strb;
                wvalid <= 1'b1;
            end

            @(posedge aclk);

            if (awvalid && awready) begin
                awvalid <= 1'b0;
                aw_done = 1'b1;
            end
            if (wvalid && wready) begin
                wvalid <= 1'b0;
                w_done = 1'b1;
            end

            if (bvalid) begin
                if (bready) begin
                    resp   = bresp;
                    bready <= 1'b0;
                    b_done = 1'b1;
                end else begin
                    b_wait = b_wait + 1;
                    if (b_wait >= b_delay) begin
                        bready <= 1'b1;
                    end
                end
            end

            cyc = cyc + 1;
            if (cyc > 100) begin
                $display("[FATAL] axi_write_ex timeout at addr=0x%02h", addr);
                $fatal(1);
            end
        end
    endtask

    task automatic axi_write(
        input logic [ADDR_WIDTH-1:0] addr,
        input logic [31:0]           data,
        input logic [3:0]            strb = 4'hF
    );
        logic [1:0] resp;
        axi_write_ex(addr, data, strb, 0, 0, 0, resp);
        check_resp($sformatf("WR 0x%02h", addr), resp, RESP_OKAY);
    endtask

    task automatic axi_read_ex(
        input  logic [ADDR_WIDTH-1:0] addr,
        input  integer                r_delay,
        output logic [31:0]           data,
        output logic [1:0]            resp
    );
        integer cyc;
        integer r_wait;
        bit ar_done, r_done;

        ar_done = 1'b0;
        r_done  = 1'b0;
        cyc     = 0;
        r_wait  = 0;

        araddr  <= addr;
        arprot  <= 3'b000;
        arvalid <= 1'b1;
        rready  <= (r_delay == 0);

        while (!r_done) begin
            @(posedge aclk);

            if (arvalid && arready) begin
                arvalid <= 1'b0;
                ar_done = 1'b1;
            end

            if (rvalid) begin
                if (rready) begin
                    data   = rdata;
                    resp   = rresp;
                    rready <= 1'b0;
                    r_done = 1'b1;
                end else begin
                    r_wait = r_wait + 1;
                    if (r_wait >= r_delay) begin
                        rready <= 1'b1;
                    end
                end
            end

            cyc = cyc + 1;
            if (cyc > 100) begin
                $display("[FATAL] axi_read_ex timeout at addr=0x%02h", addr);
                $fatal(1);
            end
        end
        if (!ar_done) begin
            $display("[FAIL] rvalid completed without ar_done");
            fail_count = fail_count + 1;
        end
    endtask

    task automatic axi_read(
        input  logic [ADDR_WIDTH-1:0] addr,
        output logic [31:0]           data
    );
        logic [1:0] resp;
        axi_read_ex(addr, 0, data, resp);
        check_resp($sformatf("RD 0x%02h", addr), resp, RESP_OKAY);
    endtask

    task automatic check_reg(
        input string                 label,
        input logic [ADDR_WIDTH-1:0] addr,
        input logic [31:0]           expected
    );
        logic [31:0] got;
        axi_read(addr, got);
        check_eq32(label, got, expected);
    endtask

    // -------------------------------------------------------------------------
    // Main test sequence
    // -------------------------------------------------------------------------
    function automatic logic [31:0] apply_strb(
        input logic [31:0] old_val,
        input logic [31:0] new_val,
        input logic [3:0]  s
    );
        logic [31:0] mask;
        mask = {{8{s[3]}}, {8{s[2]}}, {8{s[1]}}, {8{s[0]}}};
        return (old_val & ~mask) | (new_val & mask);
    endfunction

    initial begin
        logic [31:0] rd;
        logic [1:0]  resp;
        logic [1:0]  wr_resp, rd_resp;
        integer      i, pwm_high_cnt;
        logic [31:0] shadow_gpio_out, shadow_gpio_dir, shadow_tmr_load, shadow_tmr_presc, shadow_tmr_cmp;
        logic [31:0] rand_val;
        logic [3:0]  rand_strb;
        integer      sel, aw_d, w_d, b_d, r_d;
        integer      seed;
        logic [31:0] wr_d;
        logic [ADDR_WIDTH-1:0] wr_a, rd_a;
        bit          concurrent_ovf_seen;

        seed = 32'hC0FFEE42;
        $display("=== AXI4-Lite GPIO/Timer Testbench Start ===");

        // ---------------------------------------------------------------------
        // Test 1: Reset state & ID register
        // ---------------------------------------------------------------------
        $display("[TEST 1] Reset values and ID register");
        reset_dut(5);

        check_eq32("RST gpio_out", {16'd0, gpio_out}, 32'd0);
        check_eq32("RST gpio_oe",  {16'd0, gpio_oe},  32'd0);
        check_eq1 ("RST timer_pwm", timer_pwm, 1'b0);
        check_eq1 ("RST gpio_irq",  gpio_irq,  1'b0);
        check_eq1 ("RST timer_irq", timer_irq, 1'b0);
        check_eq1 ("RST irq",       irq,       1'b0);

        check_reg("ID",            ADDR_ID,            EXPECTED_ID);
        check_reg("GPIO_DATA_OUT", ADDR_GPIO_DATA_OUT, 32'd0);
        check_reg("GPIO_DATA_IN",  ADDR_GPIO_DATA_IN,  32'd0);
        check_reg("GPIO_DIR",      ADDR_GPIO_DIR,      32'd0);
        check_reg("GPIO_INT_EN",   ADDR_GPIO_INT_EN,   32'd0);
        check_reg("GPIO_INT_TYPE", ADDR_GPIO_INT_TYPE, 32'd0);
        check_reg("GPIO_INT_POL",  ADDR_GPIO_INT_POL,  32'd0);
        check_reg("GPIO_INT_BOTH", ADDR_GPIO_INT_BOTH, 32'd0);
        // Raw status reflects active-low level (INT_TYPE=0, INT_POL=0) while gpio_in=0;
        // INT_EN=0 ensures gpio_irq and IRQ_SUMMARY remain deasserted.
        check_reg("GPIO_INT_STS (raw active-low)", ADDR_GPIO_INT_STS, 32'h0000_FFFF);
        gpio_in <= 16'hFFFF;
        repeat (3) @(posedge aclk);
        check_reg("GPIO_INT_STS (all inputs high)", ADDR_GPIO_INT_STS, 32'd0);
        gpio_in <= 16'h0000;
        repeat (3) @(posedge aclk);
        check_reg("TMR_CTRL",      ADDR_TMR_CTRL,      32'd0);
        check_reg("TMR_PRESCALE",  ADDR_TMR_PRESCALE,  32'd0);
        check_reg("TMR_LOAD",      ADDR_TMR_LOAD,      32'd0);
        check_reg("TMR_COUNT",     ADDR_TMR_COUNT,     32'd0);
        check_reg("TMR_CMP",       ADDR_TMR_CMP,       32'd0);
        check_reg("TMR_INT_STS",   ADDR_TMR_INT_STS,   32'd0);
        check_reg("TMR_INT_EN",    ADDR_TMR_INT_EN,    32'd0);
        check_reg("IRQ_SUMMARY",   ADDR_IRQ_SUMMARY,   32'd0);

        // ---------------------------------------------------------------------
        // Test 2: AXI4-Lite AW/W skew, backpressure, and simultaneous R/W
        // ---------------------------------------------------------------------
        $display("[TEST 2] AXI4-Lite channel skew, backpressure, concurrent R/W");
        // Simultaneous AW + W
        axi_write_ex(ADDR_TMR_LOAD, 32'h1122_3344, 4'hF, 0, 0, 0, resp);
        check_resp("AW+W same cycle", resp, RESP_OKAY);
        check_reg("TMR_LOAD after same cycle", ADDR_TMR_LOAD, 32'h1122_3344);

        // AW before W (skew = 3 cycles) + B backpressure (4 cycles)
        axi_write_ex(ADDR_TMR_LOAD, 32'h5566_7788, 4'hF, 0, 3, 4, resp);
        check_resp("AW before W + B stall", resp, RESP_OKAY);
        axi_read_ex(ADDR_TMR_LOAD, 4, rd, resp);
        check_resp("RD with R stall", resp, RESP_OKAY);
        check_eq32("TMR_LOAD after AW-first", rd, 32'h5566_7788);

        // W before AW (skew = 4 cycles) + B backpressure (3 cycles)
        axi_write_ex(ADDR_TMR_CMP, 32'hAABB_CCDD, 4'hF, 4, 0, 3, resp);
        check_resp("W before AW + B stall", resp, RESP_OKAY);
        axi_read_ex(ADDR_TMR_CMP, 3, rd, resp);
        check_resp("RD CMP with R stall", resp, RESP_OKAY);
        check_eq32("TMR_CMP after W-first", rd, 32'hAABB_CCDD);

        // Simultaneous Read and Write in parallel
        fork
            begin
                axi_write_ex(ADDR_TMR_LOAD, 32'hDEAD_BEEF, 4'hF, 0, 0, 2, wr_resp);
            end
            begin
                axi_read_ex(ADDR_ID, 2, rd, rd_resp);
            end
        join
        check_resp("Concurrent WR", wr_resp, RESP_OKAY);
        check_resp("Concurrent RD", rd_resp, RESP_OKAY);
        check_eq32("Concurrent RD ID", rd, EXPECTED_ID);
        check_reg("Concurrent WR persisted", ADDR_TMR_LOAD, 32'hDEAD_BEEF);

        // ---------------------------------------------------------------------
        // Test 3: Address decoding, SLVERR, and RO register protection
        // ---------------------------------------------------------------------
        $display("[TEST 3] SLVERR on unaligned/unmapped accesses & RO writes");
        axi_write_ex(8'h39, 32'hFFFF_FFFF, 4'hF, 0, 0, 0, resp);
        check_resp("Unaligned WR 0x39", resp, RESP_SLVERR);
        axi_write_ex(8'h3A, 32'hFFFF_FFFF, 4'hF, 0, 0, 0, resp);
        check_resp("Unaligned WR 0x3A", resp, RESP_SLVERR);
        axi_write_ex(8'h50, 32'h1234_5678, 4'hF, 0, 0, 0, resp);
        check_resp("Unmapped WR 0x50", resp, RESP_SLVERR);
        axi_write_ex(8'hFC, 32'h1234_5678, 4'hF, 0, 0, 0, resp);
        check_resp("Unmapped WR 0xFC", resp, RESP_SLVERR);

        // Verify TMR_LOAD was NOT corrupted
        check_reg("TMR_LOAD uncorrupted after SLVERR", ADDR_TMR_LOAD, 32'hDEAD_BEEF);

        axi_read_ex(8'h02, 0, rd, resp);
        check_resp("Unaligned RD 0x02", resp, RESP_SLVERR);
        check_eq32("Unaligned RD data=0", rd, 32'd0);

        axi_read_ex(8'h50, 0, rd, resp);
        check_resp("Unmapped RD 0x50", resp, RESP_SLVERR);
        check_eq32("Unmapped RD data=0", rd, 32'd0);

        // RO writes should return OKAY and leave RO values unchanged
        axi_write(ADDR_ID, 32'h0000_0000);
        check_reg("ID unchanged after WR", ADDR_ID, EXPECTED_ID);
        axi_write(ADDR_GPIO_DATA_IN, 32'hFFFF_FFFF);
        check_reg("GPIO_DATA_IN unchanged", ADDR_GPIO_DATA_IN, 32'd0);
        axi_write(ADDR_IRQ_SUMMARY, 32'hFFFF_FFFF);
        check_reg("IRQ_SUMMARY unchanged", ADDR_IRQ_SUMMARY, 32'd0);

        // ---------------------------------------------------------------------
        // Test 4: Byte-strobe (wstrb) support
        // ---------------------------------------------------------------------
        $display("[TEST 4] Byte-strobe masking");
        axi_write(ADDR_TMR_LOAD, 32'h1122_3344, 4'hF);
        axi_write(ADDR_TMR_LOAD, 32'hAABB_CCDD, 4'b0001);
        check_reg("WSTRB 0001", ADDR_TMR_LOAD, 32'h1122_33DD);
        axi_write(ADDR_TMR_LOAD, 32'hAABB_CCEE, 4'b0010);
        check_reg("WSTRB 0010", ADDR_TMR_LOAD, 32'h1122_CCDD);
        axi_write(ADDR_TMR_LOAD, 32'h9988_7766, 4'b1100);
        check_reg("WSTRB 1100", ADDR_TMR_LOAD, 32'h9988_CCDD);
        axi_write(ADDR_TMR_LOAD, 32'h0000_0000, 4'b0000);
        check_reg("WSTRB 0000 no-op", ADDR_TMR_LOAD, 32'h9988_CCDD);

        // Prescaler upper 16 bits must read 0
        axi_write(ADDR_TMR_PRESCALE, 32'hFFFF_1234, 4'hF);
        check_reg("TMR_PRESCALE 16-bit clamp", ADDR_TMR_PRESCALE, 32'h0000_1234);

        // ---------------------------------------------------------------------
        // Test 5: GPIO outputs, atomic SET/CLR/TGL, 2-FF sync, and interrupts
        // ---------------------------------------------------------------------
        $display("[TEST 5] GPIO outputs, atomic SET/CLR/TGL, sync, interrupts");
        axi_write(ADDR_GPIO_DIR, 32'hFFFF_00FF, 4'hF);
        check_reg("GPIO_DIR clamp", ADDR_GPIO_DIR, 32'h0000_00FF);
        check_eq32("gpio_oe pin", {16'd0, gpio_oe}, 32'h0000_00FF);

        axi_write(ADDR_GPIO_DATA_OUT, 32'h0000_A55A, 4'hF);
        check_eq32("gpio_out direct", {16'd0, gpio_out}, 32'h0000_A55A);

        // Byte-strobed write on GPIO_DATA_OUT
        axi_write(ADDR_GPIO_DATA_OUT, 32'h0000_1234, 4'b0001);
        check_eq32("gpio_out wstrb", {16'd0, gpio_out}, 32'h0000_A534);

        // Atomic SET / CLR / TGL
        axi_write(ADDR_GPIO_OUT_SET, 32'h0000_0F00, 4'hF);
        check_eq32("gpio_out SET", {16'd0, gpio_out}, 32'h0000_AF34);
        axi_write(ADDR_GPIO_OUT_CLR, 32'h0000_0030, 4'hF);
        check_eq32("gpio_out CLR", {16'd0, gpio_out}, 32'h0000_AF04);
        axi_write(ADDR_GPIO_OUT_TGL, 32'h0000_00FF, 4'hF);
        check_eq32("gpio_out TGL", {16'd0, gpio_out}, 32'h0000_AFFB);

        // Strobe-masked atomic SET (only byte 0 enabled)
        axi_write(ADDR_GPIO_OUT_SET, 32'h0000_FFFF, 4'b0001);
        check_eq32("gpio_out SET wstrb", {16'd0, gpio_out}, 32'h0000_AFFF);

        // WO registers read back 0
        check_reg("GPIO_OUT_SET WO=0", ADDR_GPIO_OUT_SET, 32'd0);
        check_reg("GPIO_OUT_CLR WO=0", ADDR_GPIO_OUT_CLR, 32'd0);
        check_reg("GPIO_OUT_TGL WO=0", ADDR_GPIO_OUT_TGL, 32'd0);

        // 2-FF synchronizer check
        gpio_in <= 16'h0000;
        repeat (4) @(posedge aclk);
        check_reg("GPIO_DATA_IN baseline", ADDR_GPIO_DATA_IN, 32'h0000_0000);

        @(negedge aclk);
        gpio_in = 16'hCAFE;
        // Cycle 1 after change: sync1 captures 0xCAFE, sync2 is still 0x0000
        @(posedge aclk);
        #1;
        check_eq32("Sync stage 1 not visible yet", {16'd0, dut.u_gpio.rd_data_in}, 32'h0000_0000);
        // Cycle 2 after change: sync2 captures 0xCAFE
        @(posedge aclk);
        #1;
        check_eq32("Sync stage 2 visible", {16'd0, dut.u_gpio.rd_data_in}, 32'h0000_CAFE);
        check_reg("GPIO_DATA_IN readback", ADDR_GPIO_DATA_IN, 32'h0000_CAFE);

        // GPIO interrupts:
        //   pin 0: rising edge
        //   pin 1: falling edge
        //   pin 2: both edges
        //   pin 3: active-high level
        //   pin 4: active-low level
        gpio_in <= 16'h0010; // keep pin 4 high initially so low-level IRQ doesn't fire yet
        repeat (4) @(posedge aclk);
        axi_write(ADDR_GPIO_INT_TYPE, 32'h0000_FFE7); // pins 2:0 & 15:5 edge, 4:3 level
        axi_write(ADDR_GPIO_INT_POL,  32'h0000_0009); // pin 0 rising, pin 3 high
        axi_write(ADDR_GPIO_INT_BOTH, 32'h0000_0004); // pin 2 both edges
        axi_write(ADDR_GPIO_INT_STS,  32'h0000_FFFF); // clear any prior edge latches
        axi_write(ADDR_GPIO_INT_EN,   32'h0000_001F); // enable pins 4:0
        repeat (2) @(posedge aclk);
        check_eq1("GPIO IRQ idle", gpio_irq, 1'b0);

        // Rising edge on pin 0
        gpio_in[0] <= 1'b1;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO rising IRQ asserted", gpio_irq, 1'b1);
        check_eq1("Top irq asserted (GPIO)",  irq,      1'b1);
        check_reg("GPIO_INT_STS pin 0", ADDR_GPIO_INT_STS, 32'h0000_0001);
        check_reg("IRQ_SUMMARY GPIO",   ADDR_IRQ_SUMMARY,  32'h0000_0001);
        axi_write(ADDR_GPIO_INT_STS, 32'h0000_0001); // W1C pin 0
        check_eq1("GPIO rising IRQ cleared", gpio_irq, 1'b0);

        // Falling edge on pin 1
        gpio_in[1] <= 1'b1;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO pin 1 rise ignored", gpio_irq, 1'b0);
        gpio_in[1] <= 1'b0;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO falling IRQ asserted", gpio_irq, 1'b1);
        check_reg("GPIO_INT_STS pin 1", ADDR_GPIO_INT_STS, 32'h0000_0002);
        axi_write(ADDR_GPIO_INT_STS, 32'h0000_0002);
        check_eq1("GPIO falling IRQ cleared", gpio_irq, 1'b0);

        // Both edges on pin 2
        gpio_in[2] <= 1'b1;
        repeat (4) @(posedge aclk);
        check_reg("GPIO_INT_STS pin 2 rise", ADDR_GPIO_INT_STS, 32'h0000_0004);
        axi_write(ADDR_GPIO_INT_STS, 32'h0000_0004);
        check_eq1("GPIO pin 2 rise cleared", gpio_irq, 1'b0);
        gpio_in[2] <= 1'b0;
        repeat (4) @(posedge aclk);
        check_reg("GPIO_INT_STS pin 2 fall", ADDR_GPIO_INT_STS, 32'h0000_0004);
        axi_write(ADDR_GPIO_INT_STS, 32'h0000_0004);
        check_eq1("GPIO pin 2 fall cleared", gpio_irq, 1'b0);

        // High-level IRQ on pin 3
        gpio_in[3] <= 1'b1;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO high-level IRQ active", gpio_irq, 1'b1);
        axi_write(ADDR_GPIO_INT_STS, 32'h0000_0008); // W1C cannot clear active level
        check_eq1("GPIO high-level IRQ persists", gpio_irq, 1'b1);
        gpio_in[3] <= 1'b0;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO high-level IRQ drops", gpio_irq, 1'b0);

        // Low-level IRQ on pin 4
        gpio_in[4] <= 1'b0;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO low-level IRQ active", gpio_irq, 1'b1);
        check_reg("GPIO_INT_STS pin 4", ADDR_GPIO_INT_STS, 32'h0000_0010);
        gpio_in[4] <= 1'b1;
        repeat (4) @(posedge aclk);
        check_eq1("GPIO low-level IRQ drops", gpio_irq, 1'b0);

        // Disable GPIO IRQs for timer tests
        axi_write(ADDR_GPIO_INT_EN, 32'd0);

        // ---------------------------------------------------------------------
        // Test 6: Timer (down/up auto-reload, one-shot, prescaler, CMP, PWM)
        // ---------------------------------------------------------------------
        $display("[TEST 6] Timer down/up, one-shot, prescaler, CMP/OVF IRQ, PWM");
        // Reset timer state cleanly
        axi_write(ADDR_TMR_CTRL,     32'd0);
        axi_write(ADDR_TMR_INT_STS,  32'h3);
        axi_write(ADDR_TMR_PRESCALE, 32'd0);
        axi_write(ADDR_TMR_LOAD,     32'd9); // 10 ticks per period (9..0)
        axi_write(ADDR_TMR_CMP,      32'd3); // 30% duty cycle (count < 3 -> {0,1,2})
        axi_write(ADDR_TMR_INT_EN,   32'b11);

        // Down-count, auto-reload, PWM enabled, IRQ enabled, SOFT_LOAD
        axi_write(ADDR_TMR_CTRL, 32'b10_1111); // SOFT_LOAD=1, DIR=0, IRQ=1, PWM=1, AR=1, EN=1
        // SOFT_LOAD must read back as 0
        check_reg("TMR_CTRL SOFT_LOAD reads 0", ADDR_TMR_CTRL, 32'b00_1111);

        // Measure PWM duty cycle over 4 exact periods (40 cycles)
        // First wait for clean start of a period (count == 0 -> wrap next)
        while (dut.u_timer.rd_count != 32'd9) @(posedge aclk);
        pwm_high_cnt = 0;
        for (i = 0; i < 40; i = i + 1) begin
            #1;
            if (timer_pwm) pwm_high_cnt = pwm_high_cnt + 1;
            @(posedge aclk);
        end
        check_eq32("PWM 30% duty (12/40 cycles)", pwm_high_cnt, 32'd12);

        // Both OVF and CMP flags should have fired
        check_eq1("timer_irq asserted", timer_irq, 1'b1);
        check_eq1("top irq asserted (timer)", irq, 1'b1);
        check_reg("TMR_INT_STS OVF+CMP", ADDR_TMR_INT_STS, 32'h3);
        check_reg("IRQ_SUMMARY OVF+CMP", ADDR_IRQ_SUMMARY, 32'h6);

        // Clear only CMP, verify OVF keeps timer_irq high
        axi_write(ADDR_TMR_CTRL, 32'b00_1010); // stop timer while checking W1C
        axi_write(ADDR_TMR_INT_STS, 32'h2);
        check_reg("TMR_INT_STS OVF only", ADDR_TMR_INT_STS, 32'h1);
        check_eq1("timer_irq still high (OVF)", timer_irq, 1'b1);
        axi_write(ADDR_TMR_INT_STS, 32'h1);
        check_reg("TMR_INT_STS cleared", ADDR_TMR_INT_STS, 32'h0);
        check_eq1("timer_irq cleared", timer_irq, 1'b0);

        // PWM 0% and 100% and disabled checks
        axi_write(ADDR_TMR_CMP, 32'd0);
        axi_write(ADDR_TMR_CTRL, 32'b10_0111); // PWM=1, AR=1, EN=1, SOFT_LOAD=1
        pwm_high_cnt = 0;
        for (i = 0; i < 20; i = i + 1) begin
            #1; if (timer_pwm) pwm_high_cnt = pwm_high_cnt + 1; @(posedge aclk);
        end
        check_eq32("PWM 0% duty", pwm_high_cnt, 32'd0);

        axi_write(ADDR_TMR_CMP, 32'd10); // > max count 9
        pwm_high_cnt = 0;
        for (i = 0; i < 20; i = i + 1) begin
            #1; if (timer_pwm) pwm_high_cnt = pwm_high_cnt + 1; @(posedge aclk);
        end
        check_eq32("PWM 100% duty", pwm_high_cnt, 32'd20);

        axi_write(ADDR_TMR_CTRL, 32'b00_0011); // PWM_EN=0
        #1;
        check_eq1("PWM disabled forces 0", timer_pwm, 1'b0);

        // Down-count one-shot with prescaler = 3 (1 tick every 4 clock cycles)
        axi_write(ADDR_TMR_CTRL,     32'd0);
        axi_write(ADDR_TMR_INT_STS,  32'h3);
        axi_write(ADDR_TMR_PRESCALE, 32'd3);
        axi_write(ADDR_TMR_LOAD,     32'd4); // 5 ticks * 4 cycles = 20 cycles
        axi_write(ADDR_TMR_INT_EN,   32'h1); // OVF only
        axi_write(ADDR_TMR_CTRL,     32'b10_1001); // SOFT_LOAD=1, DIR=0, IRQ=1, AR=0 (one-shot), EN=1
        repeat (30) @(posedge aclk);
        check_reg("One-shot down COUNT=0", ADDR_TMR_COUNT, 32'd0);
        check_reg("One-shot down EN self-cleared", ADDR_TMR_CTRL, 32'b00_1000);
        check_reg("One-shot down OVF flag", ADDR_TMR_INT_STS, 32'h1);
        check_eq1("One-shot down timer_irq", timer_irq, 1'b1);

        // Up-count one-shot with prescaler = 1 (1 tick every 2 cycles)
        axi_write(ADDR_TMR_INT_STS,  32'h3);
        axi_write(ADDR_TMR_PRESCALE, 32'd1);
        axi_write(ADDR_TMR_LOAD,     32'd5);
        axi_write(ADDR_TMR_CMP,      32'd3);
        axi_write(ADDR_TMR_INT_EN,   32'h3);
        axi_write(ADDR_TMR_CTRL,     32'b11_1001); // SOFT_LOAD=1, DIR=1(up), IRQ=1, AR=0, EN=1
        repeat (20) @(posedge aclk);
        check_reg("One-shot up COUNT=LOAD", ADDR_TMR_COUNT, 32'd5);
        check_reg("One-shot up EN self-cleared", ADDR_TMR_CTRL, 32'b01_1000);
        check_reg("One-shot up OVF+CMP", ADDR_TMR_INT_STS, 32'h3);

        // Global IRQ_EN gating test
        axi_write(ADDR_TMR_CTRL, 32'b01_0000); // IRQ_EN=0
        check_eq1("Global IRQ_EN=0 masks timer_irq", timer_irq, 1'b0);
        check_reg("IRQ_SUMMARY masked when IRQ_EN=0", ADDR_IRQ_SUMMARY, 32'h0);
        axi_write(ADDR_TMR_INT_STS, 32'h3);

        // Up-count auto-reload + PWM duty verification (load=9, cmp=7 -> 70%)
        axi_write(ADDR_TMR_PRESCALE, 32'd0);
        axi_write(ADDR_TMR_LOAD,     32'd9);
        axi_write(ADDR_TMR_CMP,      32'd7);
        axi_write(ADDR_TMR_CTRL,     32'b11_0111); // SOFT_LOAD=1, DIR=1, PWM=1, AR=1, EN=1
        while (dut.u_timer.rd_count != 32'd0) @(posedge aclk);
        pwm_high_cnt = 0;
        for (i = 0; i < 40; i = i + 1) begin
            #1; if (timer_pwm) pwm_high_cnt = pwm_high_cnt + 1; @(posedge aclk);
        end
        check_eq32("Up-count PWM 70% duty (28/40 cycles)", pwm_high_cnt, 32'd28);

        // Direct TMR_COUNT write while stopped
        axi_write(ADDR_TMR_CTRL,  32'd0);
        axi_write(ADDR_TMR_COUNT, 32'h1234_5678);
        check_reg("TMR_COUNT direct RW", ADDR_TMR_COUNT, 32'h1234_5678);

        // ---------------------------------------------------------------------
        // Test 7: Same-cycle HW event vs SW W1C priority check
        // ---------------------------------------------------------------------
        $display("[TEST 7] Same-cycle HW event vs SW W1C priority");
        axi_write(ADDR_TMR_CTRL,     32'd0);
        axi_write(ADDR_TMR_INT_STS,  32'h3);
        axi_write(ADDR_TMR_PRESCALE, 32'd0);
        axi_write(ADDR_TMR_LOAD,     32'd0); // OVF every cycle when enabled!
        axi_write(ADDR_TMR_INT_EN,   32'h1);
        axi_write(ADDR_TMR_CTRL,     32'b10_1011); // SOFT_LOAD=1, IRQ=1, AR=1, EN=1
        concurrent_ovf_seen = 1'b0;
        repeat (5) begin
            axi_write(ADDR_TMR_INT_STS, 32'h1);
            if (dut.u_timer.rd_int_sts[0] === 1'b1) concurrent_ovf_seen = 1'b1;
        end
        check_eq1("HW OVF wins over same-cycle W1C", concurrent_ovf_seen, 1'b1);
        axi_write(ADDR_TMR_CTRL,    32'd0);
        axi_write(ADDR_TMR_INT_STS, 32'h3);

        // ---------------------------------------------------------------------
        // Test 8: Randomized stress test (200 transactions vs golden model)
        // ---------------------------------------------------------------------
        $display("[TEST 8] Randomized AXI4-Lite stress test (200 iterations)");
        reset_dut(4);
        shadow_gpio_out  = 32'd0;
        shadow_gpio_dir  = 32'd0;
        shadow_tmr_load  = 32'd0;
        shadow_tmr_presc = 32'd0;
        shadow_tmr_cmp   = 32'd0;

        for (i = 0; i < 200; i = i + 1) begin
            sel       = $urandom(seed) % 5;
            rand_val  = $urandom(seed);
            rand_strb = $urandom(seed) & 4'hF;
            aw_d      = $urandom(seed) % 4;
            w_d       = $urandom(seed) % 4;
            b_d       = $urandom(seed) % 4;
            r_d       = $urandom(seed) % 4;

            case (sel)
                0: begin
                    wr_a = ADDR_GPIO_DATA_OUT;
                    shadow_gpio_out = apply_strb(shadow_gpio_out, rand_val, rand_strb) & {16'd0, GPIO_MASK};
                    rd_a = ADDR_GPIO_DATA_OUT;
                    wr_d = shadow_gpio_out;
                end
                1: begin
                    wr_a = ADDR_GPIO_DIR;
                    shadow_gpio_dir = apply_strb(shadow_gpio_dir, rand_val, rand_strb) & {16'd0, GPIO_MASK};
                    rd_a = ADDR_GPIO_DIR;
                    wr_d = shadow_gpio_dir;
                end
                2: begin
                    wr_a = ADDR_TMR_LOAD;
                    shadow_tmr_load = apply_strb(shadow_tmr_load, rand_val, rand_strb);
                    rd_a = ADDR_TMR_LOAD;
                    wr_d = shadow_tmr_load;
                end
                3: begin
                    wr_a = ADDR_TMR_PRESCALE;
                    shadow_tmr_presc = apply_strb(shadow_tmr_presc, rand_val, rand_strb) & 32'h0000_FFFF;
                    rd_a = ADDR_TMR_PRESCALE;
                    wr_d = shadow_tmr_presc;
                end
                default: begin
                    wr_a = ADDR_TMR_CMP;
                    shadow_tmr_cmp = apply_strb(shadow_tmr_cmp, rand_val, rand_strb);
                    rd_a = ADDR_TMR_CMP;
                    wr_d = shadow_tmr_cmp;
                end
            endcase

            axi_write_ex(wr_a, rand_val, rand_strb, aw_d, w_d, b_d, resp);
            check_resp($sformatf("RAND WR #%0d", i), resp, RESP_OKAY);

            axi_read_ex(rd_a, r_d, rd, resp);
            check_resp($sformatf("RAND RD #%0d", i), resp, RESP_OKAY);
            check_eq32($sformatf("RAND CHK #%0d addr=0x%02h", i, rd_a), rd, wr_d);
        end

        // ---------------------------------------------------------------------
        // Test 9: Mid-operation synchronous reset recovery
        // ---------------------------------------------------------------------
        $display("[TEST 9] Mid-operation reset recovery");
        axi_write(ADDR_GPIO_DIR,      32'h0000_FFFF);
        axi_write(ADDR_GPIO_DATA_OUT, 32'h0000_5A5A);
        axi_write(ADDR_TMR_LOAD,      32'h0000_000A);
        axi_write(ADDR_TMR_CTRL,      32'b10_1111);
        reset_dut(4);
        check_reg("Post-reset GPIO_DATA_OUT", ADDR_GPIO_DATA_OUT, 32'd0);
        check_reg("Post-reset GPIO_DIR",      ADDR_GPIO_DIR,      32'd0);
        check_reg("Post-reset TMR_CTRL",      ADDR_TMR_CTRL,      32'd0);
        check_reg("Post-reset TMR_LOAD",      ADDR_TMR_LOAD,      32'd0);
        check_reg("Post-reset TMR_COUNT",     ADDR_TMR_COUNT,     32'd0);
        check_eq1("Post-reset irq=0", irq, 1'b0);

        // ---------------------------------------------------------------------
        // Summary
        // ---------------------------------------------------------------------
        $display("==============================================");
        $display("Checks passed : %0d", pass_count);
        $display("Checks failed : %0d", fail_count);
        $display("AXI4L errors  : %0d", chk_errors);
        $display("==============================================");

        if ((fail_count == 0) && (chk_errors == 0)) begin
            $display("RESULT: ALL TESTS PASSED");
            $finish;
        end else begin
            $display("RESULT: FAILED");
            $fatal(1);
        end
    end

endmodule
