`timescale 1ns / 1ps

// 32-bit prescaled timer core with up/down counting, auto-reload or one-shot,
// PWM output, compare match & overflow/timeout interrupts.
module timer_core (
    input  wire        clk,
    input  wire        rst_n,

    // Register interface
    input  wire [31:0] wr_data,
    input  wire [31:0] wr_mask,

    input  wire        wr_ctrl_en,
    input  wire        wr_prescale_en,
    input  wire        wr_load_en,
    input  wire        wr_count_en,
    input  wire        wr_cmp_en,
    input  wire        wr_int_sts_w1c_en,
    input  wire        wr_int_en_en,

    output wire [31:0] rd_ctrl,
    output wire [31:0] rd_prescale,
    output wire [31:0] rd_load,
    output wire [31:0] rd_count,
    output wire [31:0] rd_cmp,
    output wire [31:0] rd_int_sts,
    output wire [31:0] rd_int_en,

    // Outputs
    output wire        ovf_irq_pending,
    output wire        cmp_irq_pending,
    output wire        timer_irq,
    output wire        timer_pwm
);

    // TMR_CTRL bit definitions:
    //   [0] EN          - Timer enable
    //   [1] AUTO_RELOAD - 1 = periodic reload, 0 = one-shot
    //   [2] PWM_EN      - 1 = drive timer_pwm output
    //   [3] IRQ_EN      - Global timer interrupt enable
    //   [4] COUNT_DIR   - 0 = down-count, 1 = up-count
    //   [5] SOFT_LOAD   - Write-1-pulse: load counter & reset prescaler (reads 0)
    reg [4:0]  ctrl_q;
    reg [15:0] prescale_q;
    reg [15:0] presc_cnt_q;
    reg [31:0] load_q;
    reg [31:0] count_q;
    reg [31:0] cmp_q;
    reg [1:0]  int_sts_q; // [0] OVF, [1] CMP
    reg [1:0]  int_en_q;  // [0] OVF, [1] CMP

    wire en_w          = ctrl_q[0];
    wire auto_reload_w = ctrl_q[1];
    wire pwm_en_w      = ctrl_q[2];
    wire irq_en_w      = ctrl_q[3];
    wire count_dir_w   = ctrl_q[4];

    // New control values if TMR_CTRL is written this cycle (handles SOFT_LOAD)
    wire [4:0] ctrl_next_wr = (ctrl_q & ~wr_mask[4:0]) | (wr_data[4:0] & wr_mask[4:0]);
    wire       soft_load_w  = wr_ctrl_en & wr_mask[5] & wr_data[5];

    wire tmr_tick  = en_w && (presc_cnt_q >= prescale_q);
    wire ovf_event = tmr_tick && (count_dir_w ? (count_q == load_q) : (count_q == 32'd0));
    wire cmp_event = tmr_tick && (count_q == cmp_q);

    wire [1:0] w1c_mask = wr_int_sts_w1c_en ? (wr_data[1:0] & wr_mask[1:0]) : 2'b00;
    wire [1:0] hw_event = {cmp_event, ovf_event};

    always @(posedge clk) begin
        if (!rst_n) begin
            ctrl_q      <= 5'd0;
            prescale_q  <= 16'd0;
            presc_cnt_q <= 16'd0;
            load_q      <= 32'd0;
            count_q     <= 32'd0;
            cmp_q       <= 32'd0;
            int_sts_q   <= 2'd0;
            int_en_q    <= 2'd0;
        end else begin
            // Control register (hardware clears EN in one-shot timeout unless SW writes CTRL)
            if (wr_ctrl_en) begin
                ctrl_q <= ctrl_next_wr;
            end else if (ovf_event && !auto_reload_w) begin
                ctrl_q[0] <= 1'b0;
            end

            // Configuration registers
            if (wr_prescale_en) begin
                prescale_q <= (prescale_q & ~wr_mask[15:0]) | (wr_data[15:0] & wr_mask[15:0]);
            end
            if (wr_load_en) begin
                load_q <= (load_q & ~wr_mask) | (wr_data & wr_mask);
            end
            if (wr_cmp_en) begin
                cmp_q <= (cmp_q & ~wr_mask) | (wr_data & wr_mask);
            end
            if (wr_int_en_en) begin
                int_en_q <= (int_en_q & ~wr_mask[1:0]) | (wr_data[1:0] & wr_mask[1:0]);
            end

            // Prescaler counter
            if (soft_load_w || wr_prescale_en || !en_w) begin
                presc_cnt_q <= 16'd0;
            end else if (tmr_tick) begin
                presc_cnt_q <= 16'd0;
            end else begin
                presc_cnt_q <= presc_cnt_q + 16'd1;
            end

            // Main 32-bit timer counter (SW write / SOFT_LOAD take priority over tick)
            if (wr_count_en) begin
                count_q <= (count_q & ~wr_mask) | (wr_data & wr_mask);
            end else if (soft_load_w) begin
                count_q <= ctrl_next_wr[4] ? 32'd0 : load_q;
            end else if (tmr_tick) begin
                if (count_dir_w) begin
                    // Up-count
                    if (count_q == load_q) begin
                        count_q <= auto_reload_w ? 32'd0 : load_q;
                    end else begin
                        count_q <= count_q + 32'd1;
                    end
                end else begin
                    // Down-count
                    if (count_q == 32'd0) begin
                        count_q <= auto_reload_w ? load_q : 32'd0;
                    end else begin
                        count_q <= count_q - 32'd1;
                    end
                end
            end

            // Sticky W1C interrupt status (hardware event wins over same-cycle W1C)
            int_sts_q <= (int_sts_q & ~w1c_mask) | hw_event;
        end
    end

    // Register readbacks
    assign rd_ctrl     = {27'd0, ctrl_q};
    assign rd_prescale = {16'd0, prescale_q};
    assign rd_load     = load_q;
    assign rd_count    = count_q;
    assign rd_cmp      = cmp_q;
    assign rd_int_sts  = {30'd0, int_sts_q};
    assign rd_int_en   = {30'd0, int_en_q};

    // Interrupt & PWM outputs
    assign ovf_irq_pending = irq_en_w & int_sts_q[0] & int_en_q[0];
    assign cmp_irq_pending = irq_en_w & int_sts_q[1] & int_en_q[1];
    assign timer_irq       = ovf_irq_pending | cmp_irq_pending;
    assign timer_pwm       = pwm_en_w ? (count_q < cmp_q) : 1'b0;

endmodule
