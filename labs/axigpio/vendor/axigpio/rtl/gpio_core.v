`timescale 1ns / 1ps

// Parameterizable GPIO core with 2-FF input synchronizer,
// atomic SET/CLR/TGL output controls, and edge/level interrupts.
module gpio_core #(
    parameter integer GPIO_WIDTH = 16
) (
    input  wire                  clk,
    input  wire                  rst_n,

    // Register interface (pre-masked by byte strobes)
    input  wire [GPIO_WIDTH-1:0] wr_data,
    input  wire [GPIO_WIDTH-1:0] wr_mask,

    input  wire                  wr_data_out_en,
    input  wire                  wr_dir_en,
    input  wire                  wr_out_set_en,
    input  wire                  wr_out_clr_en,
    input  wire                  wr_out_tgl_en,
    input  wire                  wr_int_en_en,
    input  wire                  wr_int_type_en,
    input  wire                  wr_int_pol_en,
    input  wire                  wr_int_both_en,
    input  wire                  wr_int_sts_w1c_en,

    output wire [GPIO_WIDTH-1:0] rd_data_out,
    output wire [GPIO_WIDTH-1:0] rd_data_in,
    output wire [GPIO_WIDTH-1:0] rd_dir,
    output wire [GPIO_WIDTH-1:0] rd_int_en,
    output wire [GPIO_WIDTH-1:0] rd_int_type,
    output wire [GPIO_WIDTH-1:0] rd_int_pol,
    output wire [GPIO_WIDTH-1:0] rd_int_both,
    output wire [GPIO_WIDTH-1:0] rd_int_sts,

    // External GPIO pins (split tri-state interface)
    input  wire [GPIO_WIDTH-1:0] gpio_in,
    output wire [GPIO_WIDTH-1:0] gpio_out,
    output wire [GPIO_WIDTH-1:0] gpio_oe,

    // Interrupt output
    output wire                  gpio_irq
);

    reg [GPIO_WIDTH-1:0] data_out_q;
    reg [GPIO_WIDTH-1:0] dir_q;
    reg [GPIO_WIDTH-1:0] int_en_q;
    reg [GPIO_WIDTH-1:0] int_type_q; // 1 = edge, 0 = level
    reg [GPIO_WIDTH-1:0] int_pol_q;  // 1 = rising/high, 0 = falling/low
    reg [GPIO_WIDTH-1:0] int_both_q; // 1 = both edges (when edge mode)
    reg [GPIO_WIDTH-1:0] edge_latch_q;

    // 2-FF synchronizer + 1-cycle delay for edge detection
    reg [GPIO_WIDTH-1:0] sync1_q;
    reg [GPIO_WIDTH-1:0] sync2_q;
    reg [GPIO_WIDTH-1:0] sync2_d_q;

    wire [GPIO_WIDTH-1:0] rise_det;
    wire [GPIO_WIDTH-1:0] fall_det;
    wire [GPIO_WIDTH-1:0] edge_event;
    wire [GPIO_WIDTH-1:0] level_active;
    wire [GPIO_WIDTH-1:0] w1c_mask;
    wire [GPIO_WIDTH-1:0] int_sts;

    assign rise_det = sync2_q & ~sync2_d_q;
    assign fall_det = ~sync2_q & sync2_d_q;

    assign edge_event = int_type_q & (
        (int_both_q & (rise_det | fall_det)) |
        (~int_both_q & ((int_pol_q & rise_det) | (~int_pol_q & fall_det)))
    );

    assign level_active = ~int_type_q & (
        (int_pol_q & sync2_q) | (~int_pol_q & ~sync2_q)
    );

    assign w1c_mask = wr_int_sts_w1c_en ? (wr_data & wr_mask) : {GPIO_WIDTH{1'b0}};
    assign int_sts  = (int_type_q & edge_latch_q) | (~int_type_q & level_active);

    always @(posedge clk) begin
        if (!rst_n) begin
            data_out_q   <= {GPIO_WIDTH{1'b0}};
            dir_q        <= {GPIO_WIDTH{1'b0}};
            int_en_q     <= {GPIO_WIDTH{1'b0}};
            int_type_q   <= {GPIO_WIDTH{1'b0}};
            int_pol_q    <= {GPIO_WIDTH{1'b0}};
            int_both_q   <= {GPIO_WIDTH{1'b0}};
            edge_latch_q <= {GPIO_WIDTH{1'b0}};
            sync1_q      <= {GPIO_WIDTH{1'b0}};
            sync2_q      <= {GPIO_WIDTH{1'b0}};
            sync2_d_q    <= {GPIO_WIDTH{1'b0}};
        end else begin
            // Input synchronization pipeline
            sync1_q   <= gpio_in;
            sync2_q   <= sync1_q;
            sync2_d_q <= sync2_q;

            // Output data register (direct write or atomic SET/CLR/TGL)
            if (wr_data_out_en) begin
                data_out_q <= (data_out_q & ~wr_mask) | (wr_data & wr_mask);
            end else if (wr_out_set_en) begin
                data_out_q <= data_out_q | (wr_data & wr_mask);
            end else if (wr_out_clr_en) begin
                data_out_q <= data_out_q & ~(wr_data & wr_mask);
            end else if (wr_out_tgl_en) begin
                data_out_q <= data_out_q ^ (wr_data & wr_mask);
            end

            // Direction register
            if (wr_dir_en) begin
                dir_q <= (dir_q & ~wr_mask) | (wr_data & wr_mask);
            end

            // Interrupt configuration registers
            if (wr_int_en_en) begin
                int_en_q <= (int_en_q & ~wr_mask) | (wr_data & wr_mask);
            end
            if (wr_int_type_en) begin
                int_type_q <= (int_type_q & ~wr_mask) | (wr_data & wr_mask);
            end
            if (wr_int_pol_en) begin
                int_pol_q <= (int_pol_q & ~wr_mask) | (wr_data & wr_mask);
            end
            if (wr_int_both_en) begin
                int_both_q <= (int_both_q & ~wr_mask) | (wr_data & wr_mask);
            end

            // Edge interrupt latch: hardware event has priority over same-cycle W1C
            edge_latch_q <= (edge_latch_q & ~w1c_mask) | edge_event;
        end
    end

    // Register readbacks
    assign rd_data_out = data_out_q;
    assign rd_data_in  = sync2_q;
    assign rd_dir      = dir_q;
    assign rd_int_en   = int_en_q;
    assign rd_int_type = int_type_q;
    assign rd_int_pol  = int_pol_q;
    assign rd_int_both = int_both_q;
    assign rd_int_sts  = int_sts;

    // External pins and IRQ
    assign gpio_out = data_out_q;
    assign gpio_oe  = dir_q;
    assign gpio_irq = |(int_sts & int_en_q);

endmodule
