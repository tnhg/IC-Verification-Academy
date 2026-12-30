`timescale 1ns / 1ps

// AXI4-Lite Slave Peripheral integrating a parameterizable GPIO core
// and a 32-bit prescaled Timer/PWM core.
//
// Features:
//   - Independent AW/W channel latching (handles arbitrary skew & simultaneous arrival)
//   - Purely registered READY/VALID outputs (no combinational VALID->READY path)
//   - Independent concurrent read and write channels
//   - Full byte-strobe (s_axi_wstrb) support including W1C/W1S/W1T/W1P registers
//   - SLVERR response on unaligned or unmapped accesses without mutating state
module axi4l_gpio_timer #(
    parameter integer ADDR_WIDTH = 8,
    parameter integer GPIO_WIDTH = 16
) (
    input  wire                  aclk,
    input  wire                  aresetn,

    // AXI4-Lite Write Address Channel
    input  wire [ADDR_WIDTH-1:0] s_axi_awaddr,
    input  wire [2:0]            s_axi_awprot,
    input  wire                  s_axi_awvalid,
    output wire                  s_axi_awready,

    // AXI4-Lite Write Data Channel
    input  wire [31:0]           s_axi_wdata,
    input  wire [3:0]            s_axi_wstrb,
    input  wire                  s_axi_wvalid,
    output wire                  s_axi_wready,

    // AXI4-Lite Write Response Channel
    output wire [1:0]            s_axi_bresp,
    output wire                  s_axi_bvalid,
    input  wire                  s_axi_bready,

    // AXI4-Lite Read Address Channel
    input  wire [ADDR_WIDTH-1:0] s_axi_araddr,
    input  wire [2:0]            s_axi_arprot,
    input  wire                  s_axi_arvalid,
    output wire                  s_axi_arready,

    // AXI4-Lite Read Data Channel
    output wire [31:0]           s_axi_rdata,
    output wire [1:0]            s_axi_rresp,
    output wire                  s_axi_rvalid,
    input  wire                  s_axi_rready,

    // GPIO split tri-state interface
    input  wire [GPIO_WIDTH-1:0] gpio_in,
    output wire [GPIO_WIDTH-1:0] gpio_out,
    output wire [GPIO_WIDTH-1:0] gpio_oe,

    // Timer PWM output
    output wire                  timer_pwm,

    // Interrupt outputs (active-high)
    output wire                  gpio_irq,
    output wire                  timer_irq,
    output wire                  irq
);

    // Peripheral ID: "GT" + v1.0.0
    localparam [31:0] PERIPH_ID = 32'h4754_0100;

    // AXI response codes
    localparam [1:0] RESP_OKAY   = 2'b00;
    localparam [1:0] RESP_SLVERR = 2'b10;

    // Register map (word indices = byte_offset >> 2)
    localparam [5:0] REG_ID            = 6'h00; // 0x00 RO
    localparam [5:0] REG_GPIO_DATA_OUT = 6'h01; // 0x04 RW
    localparam [5:0] REG_GPIO_DATA_IN  = 6'h02; // 0x08 RO
    localparam [5:0] REG_GPIO_DIR      = 6'h03; // 0x0C RW
    localparam [5:0] REG_GPIO_OUT_SET  = 6'h04; // 0x10 WO
    localparam [5:0] REG_GPIO_OUT_CLR  = 6'h05; // 0x14 WO
    localparam [5:0] REG_GPIO_OUT_TGL  = 6'h06; // 0x18 WO
    localparam [5:0] REG_GPIO_INT_EN   = 6'h07; // 0x1C RW
    localparam [5:0] REG_GPIO_INT_TYPE = 6'h08; // 0x20 RW
    localparam [5:0] REG_GPIO_INT_POL  = 6'h09; // 0x24 RW
    localparam [5:0] REG_GPIO_INT_BOTH = 6'h0A; // 0x28 RW
    localparam [5:0] REG_GPIO_INT_STS  = 6'h0B; // 0x2C W1C/RO
    localparam [5:0] REG_TMR_CTRL      = 6'h0C; // 0x30 RW (bit 5 W1P)
    localparam [5:0] REG_TMR_PRESCALE  = 6'h0D; // 0x34 RW
    localparam [5:0] REG_TMR_LOAD      = 6'h0E; // 0x38 RW
    localparam [5:0] REG_TMR_COUNT     = 6'h0F; // 0x3C RW
    localparam [5:0] REG_TMR_CMP       = 6'h10; // 0x40 RW
    localparam [5:0] REG_TMR_INT_STS   = 6'h11; // 0x44 W1C
    localparam [5:0] REG_TMR_INT_EN    = 6'h12; // 0x48 RW
    localparam [5:0] REG_IRQ_SUMMARY   = 6'h13; // 0x4C RO

    // Protection bits are accepted but not enforced by this peripheral
    /* verilator lint_off UNUSEDSIGNAL */
    wire [5:0] unused_prot = {s_axi_awprot, s_axi_arprot};
    /* verilator lint_on UNUSEDSIGNAL */

    // -------------------------------------------------------------------------
    // AXI4-Lite Write Channel FSM
    // -------------------------------------------------------------------------
    reg                  aw_captured_q;
    reg [ADDR_WIDTH-1:0] awaddr_q;
    reg                  w_captured_q;
    reg [31:0]           wdata_q;
    reg [3:0]            wstrb_q;
    reg                  bvalid_q;
    reg [1:0]            bresp_q;

    assign s_axi_awready = ~aw_captured_q && ~bvalid_q;
    assign s_axi_wready  = ~w_captured_q  && ~bvalid_q;
    assign s_axi_bvalid  = bvalid_q;
    assign s_axi_bresp   = bresp_q;

    wire aw_hs = s_axi_awvalid && s_axi_awready;
    wire w_hs  = s_axi_wvalid  && s_axi_wready;

    wire wr_have_addr = aw_captured_q || aw_hs;
    wire wr_have_data = w_captured_q  || w_hs;
    wire wr_fire      = wr_have_addr && wr_have_data && ~bvalid_q;

    wire [ADDR_WIDTH-1:0] wr_addr_eff  = aw_captured_q ? awaddr_q : s_axi_awaddr;
    wire [31:0]           wr_data_eff  = w_captured_q  ? wdata_q  : s_axi_wdata;
    wire [3:0]            wr_strb_eff  = w_captured_q  ? wstrb_q  : s_axi_wstrb;
    wire [31:0]           wr_mask_eff  = {
        {8{wr_strb_eff[3]}},
        {8{wr_strb_eff[2]}},
        {8{wr_strb_eff[1]}},
        {8{wr_strb_eff[0]}}
    };

    wire wr_aligned = (wr_addr_eff[1:0] == 2'b00);
    wire wr_in_base;
    wire rd_aligned = (s_axi_araddr[1:0] == 2'b00);
    wire rd_in_base;

    generate
        if (ADDR_WIDTH > 8) begin : gen_hi_addr_chk
            assign wr_in_base = (wr_addr_eff[ADDR_WIDTH-1:8] == {(ADDR_WIDTH-8){1'b0}});
            assign rd_in_base = (s_axi_araddr[ADDR_WIDTH-1:8] == {(ADDR_WIDTH-8){1'b0}});
        end else begin : gen_no_hi_addr_chk
            assign wr_in_base = 1'b1;
            assign rd_in_base = 1'b1;
        end
    endgenerate

    wire [5:0] wr_reg_idx = wr_addr_eff[7:2];
    wire [5:0] rd_reg_idx = s_axi_araddr[7:2];

    // Write decode (valid write triggers register strobe; invalid returns SLVERR)
    reg wr_slverr;
    always @(*) begin
        wr_slverr = 1'b0;
        if (!wr_aligned || !wr_in_base) begin
            wr_slverr = 1'b1;
        end else begin
            case (wr_reg_idx)
                REG_ID,
                REG_GPIO_DATA_IN,
                REG_IRQ_SUMMARY: begin
                    // Read-only registers: ignore write with OKAY response
                    wr_slverr = 1'b0;
                end
                REG_GPIO_DATA_OUT,
                REG_GPIO_DIR,
                REG_GPIO_OUT_SET,
                REG_GPIO_OUT_CLR,
                REG_GPIO_OUT_TGL,
                REG_GPIO_INT_EN,
                REG_GPIO_INT_TYPE,
                REG_GPIO_INT_POL,
                REG_GPIO_INT_BOTH,
                REG_GPIO_INT_STS,
                REG_TMR_CTRL,
                REG_TMR_PRESCALE,
                REG_TMR_LOAD,
                REG_TMR_COUNT,
                REG_TMR_CMP,
                REG_TMR_INT_STS,
                REG_TMR_INT_EN: begin
                    wr_slverr = 1'b0;
                end
                default: begin
                    wr_slverr = 1'b1;
                end
            endcase
        end
    end

    wire wr_valid_en = wr_fire && wr_aligned && wr_in_base;

    always @(posedge aclk) begin
        if (!aresetn) begin
            aw_captured_q <= 1'b0;
            awaddr_q      <= {ADDR_WIDTH{1'b0}};
            w_captured_q  <= 1'b0;
            wdata_q       <= 32'd0;
            wstrb_q       <= 4'd0;
            bvalid_q      <= 1'b0;
            bresp_q       <= RESP_OKAY;
        end else begin
            if (bvalid_q && s_axi_bready) begin
                bvalid_q <= 1'b0;
            end

            if (wr_fire) begin
                aw_captured_q <= 1'b0;
                w_captured_q  <= 1'b0;
                bvalid_q      <= 1'b1;
                bresp_q       <= wr_slverr ? RESP_SLVERR : RESP_OKAY;
            end else begin
                if (aw_hs) begin
                    aw_captured_q <= 1'b1;
                    awaddr_q      <= s_axi_awaddr;
                end
                if (w_hs) begin
                    w_captured_q <= 1'b1;
                    wdata_q      <= s_axi_wdata;
                    wstrb_q      <= s_axi_wstrb;
                end
            end
        end
    end

    // -------------------------------------------------------------------------
    // Peripheral Cores
    // -------------------------------------------------------------------------
    wire [GPIO_WIDTH-1:0] gpio_rd_data_out;
    wire [GPIO_WIDTH-1:0] gpio_rd_data_in;
    wire [GPIO_WIDTH-1:0] gpio_rd_dir;
    wire [GPIO_WIDTH-1:0] gpio_rd_int_en;
    wire [GPIO_WIDTH-1:0] gpio_rd_int_type;
    wire [GPIO_WIDTH-1:0] gpio_rd_int_pol;
    wire [GPIO_WIDTH-1:0] gpio_rd_int_both;
    wire [GPIO_WIDTH-1:0] gpio_rd_int_sts;

    gpio_core #(
        .GPIO_WIDTH (GPIO_WIDTH)
    ) u_gpio (
        .clk               (aclk),
        .rst_n             (aresetn),
        .wr_data           (wr_data_eff[GPIO_WIDTH-1:0]),
        .wr_mask           (wr_mask_eff[GPIO_WIDTH-1:0]),
        .wr_data_out_en    (wr_valid_en && (wr_reg_idx == REG_GPIO_DATA_OUT)),
        .wr_dir_en         (wr_valid_en && (wr_reg_idx == REG_GPIO_DIR)),
        .wr_out_set_en     (wr_valid_en && (wr_reg_idx == REG_GPIO_OUT_SET)),
        .wr_out_clr_en     (wr_valid_en && (wr_reg_idx == REG_GPIO_OUT_CLR)),
        .wr_out_tgl_en     (wr_valid_en && (wr_reg_idx == REG_GPIO_OUT_TGL)),
        .wr_int_en_en      (wr_valid_en && (wr_reg_idx == REG_GPIO_INT_EN)),
        .wr_int_type_en    (wr_valid_en && (wr_reg_idx == REG_GPIO_INT_TYPE)),
        .wr_int_pol_en     (wr_valid_en && (wr_reg_idx == REG_GPIO_INT_POL)),
        .wr_int_both_en    (wr_valid_en && (wr_reg_idx == REG_GPIO_INT_BOTH)),
        .wr_int_sts_w1c_en (wr_valid_en && (wr_reg_idx == REG_GPIO_INT_STS)),
        .rd_data_out       (gpio_rd_data_out),
        .rd_data_in        (gpio_rd_data_in),
        .rd_dir            (gpio_rd_dir),
        .rd_int_en         (gpio_rd_int_en),
        .rd_int_type       (gpio_rd_int_type),
        .rd_int_pol        (gpio_rd_int_pol),
        .rd_int_both       (gpio_rd_int_both),
        .rd_int_sts        (gpio_rd_int_sts),
        .gpio_in           (gpio_in),
        .gpio_out          (gpio_out),
        .gpio_oe           (gpio_oe),
        .gpio_irq          (gpio_irq)
    );

    wire [31:0] tmr_rd_ctrl;
    wire [31:0] tmr_rd_prescale;
    wire [31:0] tmr_rd_load;
    wire [31:0] tmr_rd_count;
    wire [31:0] tmr_rd_cmp;
    wire [31:0] tmr_rd_int_sts;
    wire [31:0] tmr_rd_int_en;
    wire        tmr_ovf_pending;
    wire        tmr_cmp_pending;

    timer_core u_timer (
        .clk               (aclk),
        .rst_n             (aresetn),
        .wr_data           (wr_data_eff),
        .wr_mask           (wr_mask_eff),
        .wr_ctrl_en        (wr_valid_en && (wr_reg_idx == REG_TMR_CTRL)),
        .wr_prescale_en    (wr_valid_en && (wr_reg_idx == REG_TMR_PRESCALE)),
        .wr_load_en        (wr_valid_en && (wr_reg_idx == REG_TMR_LOAD)),
        .wr_count_en       (wr_valid_en && (wr_reg_idx == REG_TMR_COUNT)),
        .wr_cmp_en         (wr_valid_en && (wr_reg_idx == REG_TMR_CMP)),
        .wr_int_sts_w1c_en (wr_valid_en && (wr_reg_idx == REG_TMR_INT_STS)),
        .wr_int_en_en      (wr_valid_en && (wr_reg_idx == REG_TMR_INT_EN)),
        .rd_ctrl           (tmr_rd_ctrl),
        .rd_prescale       (tmr_rd_prescale),
        .rd_load           (tmr_rd_load),
        .rd_count          (tmr_rd_count),
        .rd_cmp            (tmr_rd_cmp),
        .rd_int_sts        (tmr_rd_int_sts),
        .rd_int_en         (tmr_rd_int_en),
        .ovf_irq_pending   (tmr_ovf_pending),
        .cmp_irq_pending   (tmr_cmp_pending),
        .timer_irq         (timer_irq),
        .timer_pwm         (timer_pwm)
    );

    assign irq = gpio_irq | timer_irq;

    // -------------------------------------------------------------------------
    // AXI4-Lite Read Channel FSM
    // -------------------------------------------------------------------------
    reg        rvalid_q;
    reg [31:0] rdata_q;
    reg [1:0]  rresp_q;

    assign s_axi_arready = ~rvalid_q;
    assign s_axi_rvalid  = rvalid_q;
    assign s_axi_rdata   = rdata_q;
    assign s_axi_rresp   = rresp_q;

    wire ar_hs = s_axi_arvalid && s_axi_arready;

    reg [31:0] rd_data_mux;
    reg        rd_slverr;

    always @(*) begin
        rd_data_mux = 32'd0;
        rd_slverr   = 1'b0;
        if (!rd_aligned || !rd_in_base) begin
            rd_slverr = 1'b1;
        end else begin
            case (rd_reg_idx)
                REG_ID:            rd_data_mux = PERIPH_ID;
                REG_GPIO_DATA_OUT: rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_data_out;
                REG_GPIO_DATA_IN:  rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_data_in;
                REG_GPIO_DIR:      rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_dir;
                REG_GPIO_OUT_SET,
                REG_GPIO_OUT_CLR,
                REG_GPIO_OUT_TGL:  rd_data_mux = 32'd0;
                REG_GPIO_INT_EN:   rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_int_en;
                REG_GPIO_INT_TYPE: rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_int_type;
                REG_GPIO_INT_POL:  rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_int_pol;
                REG_GPIO_INT_BOTH: rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_int_both;
                REG_GPIO_INT_STS:  rd_data_mux[GPIO_WIDTH-1:0] = gpio_rd_int_sts;
                REG_TMR_CTRL:      rd_data_mux = tmr_rd_ctrl;
                REG_TMR_PRESCALE:  rd_data_mux = tmr_rd_prescale;
                REG_TMR_LOAD:      rd_data_mux = tmr_rd_load;
                REG_TMR_COUNT:     rd_data_mux = tmr_rd_count;
                REG_TMR_CMP:       rd_data_mux = tmr_rd_cmp;
                REG_TMR_INT_STS:   rd_data_mux = tmr_rd_int_sts;
                REG_TMR_INT_EN:    rd_data_mux = tmr_rd_int_en;
                REG_IRQ_SUMMARY:   rd_data_mux = {29'd0, tmr_cmp_pending, tmr_ovf_pending, gpio_irq};
                default:           rd_slverr   = 1'b1;
            endcase
        end
    end

    always @(posedge aclk) begin
        if (!aresetn) begin
            rvalid_q <= 1'b0;
            rdata_q  <= 32'd0;
            rresp_q  <= RESP_OKAY;
        end else begin
            if (rvalid_q && s_axi_rready) begin
                rvalid_q <= 1'b0;
            end
            if (ar_hs) begin
                rvalid_q <= 1'b1;
                rdata_q  <= rd_data_mux;
                rresp_q  <= rd_slverr ? RESP_SLVERR : RESP_OKAY;
            end
        end
    end

endmodule
