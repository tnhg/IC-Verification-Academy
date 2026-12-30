`timescale 1ns/1ps
// ---------------------------------------------------------------------------
// cordic - pipelined CORDIC core, rotation and vectoring modes
//
// One pipeline stage per iteration (plus a quadrant pre-fold stage), so
// throughput is one operation per clock at any iteration count; the
// combinational cone per stage is one shift and one add.
//
// Angles are BAM (binary angular measure): the full circle is 2^16, so
// pi == 0x8000 and angle arithmetic wraps for free in 16-bit registers.
// The pre-fold maps any input angle into the +-pi/2 convergence range by
// negating x,y and adding pi (which in BAM is the same as subtracting).
//
// mode = 0 (rotation):  rotates (x,y) by z; feed (K^-1 * A, 0, angle) to
//                       get (A*cos, A*sin).
// mode = 1 (vectoring): drives y to 0; x_out = K*magnitude,
//                       z_out = z_in + atan2(y,x) in BAM.
//
// Outputs carry the CORDIC gain K ~= 1.6468 (documented, compensated by
// the user or by pre-scaling the inputs). x/y grow two bits over the
// 16-bit inputs; z stays 16-bit BAM.
//
// Streaming: valid/mode travel with the data through the SAME pipeline
// registers; the whole pipe advances only when the sink is ready, so
// outputs are stable under backpressure by construction.
// ---------------------------------------------------------------------------

module cordic #(
    parameter int ITER = 14
)(
    input  logic        clk,
    input  logic        rst_n,

    input  logic signed [15:0] x_in,
    input  logic signed [15:0] y_in,
    input  logic signed [15:0] z_in,       // BAM angle
    input  logic               mode_in,    // 0 rotation, 1 vectoring
    input  logic               s_valid,
    output logic               s_ready,

    output logic signed [17:0] x_out,      // gain K applied
    output logic signed [17:0] y_out,
    output logic signed [15:0] z_out,      // BAM
    output logic               m_valid,
    input  logic               m_ready
);

    localparam int XW = 18;

    // atan(2^-i) in BAM units, generated to match model/cordic_model.py
    function automatic logic signed [15:0] atan_bam(input integer i);
        case (i)
            0:  atan_bam = 16'sd8192;
            1:  atan_bam = 16'sd4836;
            2:  atan_bam = 16'sd2555;
            3:  atan_bam = 16'sd1297;
            4:  atan_bam = 16'sd651;
            5:  atan_bam = 16'sd326;
            6:  atan_bam = 16'sd163;
            7:  atan_bam = 16'sd81;
            8:  atan_bam = 16'sd41;
            9:  atan_bam = 16'sd20;
            10: atan_bam = 16'sd10;
            11: atan_bam = 16'sd5;
            12: atan_bam = 16'sd3;
            default: atan_bam = 16'sd1;
        endcase
    endfunction

    // pipeline registers: stage 0 is the pre-fold, stages 1..ITER are
    // the iterations
    logic signed [XW-1:0] xp [0:ITER];
    logic signed [XW-1:0] yp [0:ITER];
    logic signed [15:0]   zp [0:ITER];
    logic                 vp [0:ITER];
    logic                 mp [0:ITER];

    assign s_ready = m_ready;
    wire advance = m_ready;

    assign x_out   = xp[ITER];
    assign y_out   = yp[ITER];
    assign z_out   = zp[ITER];
    assign m_valid = vp[ITER];

    // quadrant fold condition: rotation folds |z| > pi/2 (top two angle
    // bits differ); vectoring folds x < 0
    wire fold = mode_in ? x_in[15] : (z_in[15] ^ z_in[14]);

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            for (int i = 0; i <= ITER; i++) begin
                xp[i] <= '0;
                yp[i] <= '0;
                zp[i] <= '0;
                vp[i] <= 1'b0;
                mp[i] <= 1'b0;
            end
        end else if (advance) begin
            // stage 0: pre-fold into the convergence range
            vp[0] <= s_valid;
            mp[0] <= mode_in;
            if (fold) begin
                xp[0] <= -{{(XW-16){x_in[15]}}, x_in};
                yp[0] <= -{{(XW-16){y_in[15]}}, y_in};
                zp[0] <= z_in + 16'sh8000;      // +-pi wraps in BAM
            end else begin
                xp[0] <= {{(XW-16){x_in[15]}}, x_in};
                yp[0] <= {{(XW-16){y_in[15]}}, y_in};
                zp[0] <= z_in;
            end

            // stages 1..ITER: one micro-rotation each
            // (rotation steers by the residual angle sign, vectoring by
            // the residual y sign)
            for (int i = 0; i < ITER; i++) begin
                vp[i+1] <= vp[i];
                mp[i+1] <= mp[i];
                if (mp[i] ? yp[i][XW-1] : ~zp[i][15]) begin
                    xp[i+1] <= xp[i] - (yp[i] >>> i);
                    yp[i+1] <= yp[i] + (xp[i] >>> i);
                    zp[i+1] <= zp[i] - atan_bam(i);
                end else begin
                    xp[i+1] <= xp[i] + (yp[i] >>> i);
                    yp[i+1] <= yp[i] - (xp[i] >>> i);
                    zp[i+1] <= zp[i] + atan_bam(i);
                end
            end
        end
    end

endmodule
