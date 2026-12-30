`timescale 1ns / 1ps

// Top-level 4x4 weight-stationary systolic array: control FSM, activation
// skew / output deskew buffers, output quantization, and the AXI4-Stream
// wrapper around pe_array.v.
//
// Two phases:
//   S_LOAD:   consumes s_axis_weight beats (one beat = all N columns'
//             weight-shift value for one row, N beats total, PRESENTED
//             IN REVERSE ROW ORDER -- row N-1 first, row 0 last. See
//             pe.v/docs/architecture.md for why the shift mechanism
//             requires this. Terminates on the beat with tlast=1.
//   S_STREAM: consumes s_axis_act beats (one beat = one row of the
//             activation matrix, columns packed low-to-high) and
//             produces m_axis_result beats (one beat = one row of the
//             result matrix, Q8.8, same packing). Never returns to
//             S_LOAD -- weights load once after reset. See
//             docs/architecture.md for the rationale.
//
// Activation skew: row r of the input needs to enter PE row r r cycles
// after row 0, so that all N terms of a given output element arrive at
// the accumulation point together (the standard systolic skew). Output
// deskew is the mirror image: column c's raw result needs (N-1-c) extra
// cycles of buffering so all N columns of a result row line up and can
// be packed into one clean output beat, instead of exposing the skew to
// the AXI consumer.
//
// pipe_en is a single global clock enable for every register in the
// design (skew buffers, the PE array, deskew buffers, the valid/last
// tracking shift register): advance every cycle EXCEPT when a valid
// result is waiting on backpressure (m_axis_result_tvalid=1 and
// m_axis_result_tready=0). A cycle with no real input just inserts a
// bubble that the valid-tracking shift register marks invalid --
// simpler to reason about and verify than per-stage skid buffers, at
// the cost of stalling the whole pipe instead of just the full part of
// it. See docs/architecture.md.
module systolic_array #(
    parameter N          = 4,
    parameter ACT_WIDTH  = 16,
    parameter PSUM_WIDTH = 34
) (
    input  wire clk,
    input  wire rst,

    input  wire [N*ACT_WIDTH-1:0] s_axis_weight_tdata,
    input  wire                   s_axis_weight_tvalid,
    output wire                   s_axis_weight_tready,
    input  wire                   s_axis_weight_tlast,

    input  wire [N*ACT_WIDTH-1:0] s_axis_act_tdata,
    input  wire                   s_axis_act_tvalid,
    output wire                   s_axis_act_tready,
    input  wire                   s_axis_act_tlast,

    output wire [N*ACT_WIDTH-1:0] m_axis_result_tdata,
    output wire                   m_axis_result_tvalid,
    input  wire                   m_axis_result_tready,
    output wire                   m_axis_result_tlast,

    output wire weights_loaded
);
    localparam S_LOAD   = 1'b0;
    localparam S_STREAM = 1'b1;
    reg state;

    localparam LATENCY = 2*N - 1; // cycles from act beat consumed to result beat valid

    // ---- control ----
    wire load_fire   = (state == S_LOAD)   && s_axis_weight_tvalid && s_axis_weight_tready;
    wire act_fire    = (state == S_STREAM) && s_axis_act_tvalid    && s_axis_act_tready;
    wire out_blocked = m_axis_result_tvalid && !m_axis_result_tready;

    wire pipe_en = (state == S_LOAD) ? s_axis_weight_tvalid : !out_blocked;

    assign s_axis_weight_tready = (state == S_LOAD);
    assign s_axis_act_tready    = (state == S_STREAM) && !out_blocked;
    assign weights_loaded       = (state == S_STREAM);

    always @(posedge clk) begin
        if (rst) begin
            state <= S_LOAD;
        end else if (load_fire && s_axis_weight_tlast) begin
            state <= S_STREAM;
        end
    end

    // ---- activation skew (row r delayed by r cycles) ----
    wire signed [ACT_WIDTH-1:0] act_lane [0:N-1];
    wire [N*ACT_WIDTH-1:0]      act_row_in;

    genvar r;
    generate
        for (r = 0; r < N; r = r + 1) begin : SKEW
            if (r == 0) begin : NO_DELAY
                assign act_lane[0] = s_axis_act_tdata[0 +: ACT_WIDTH];
            end else begin : DELAY
                reg signed [ACT_WIDTH-1:0] sr [0:r-1];
                integer k;
                always @(posedge clk) begin
                    if (rst) begin
                        for (k = 0; k < r; k = k + 1) sr[k] <= {ACT_WIDTH{1'b0}};
                    end else if (pipe_en) begin
                        sr[0] <= s_axis_act_tdata[r*ACT_WIDTH +: ACT_WIDTH];
                        for (k = 1; k < r; k = k + 1) sr[k] <= sr[k-1];
                    end
                end
                assign act_lane[r] = sr[r-1];
            end
            assign act_row_in[r*ACT_WIDTH +: ACT_WIDTH] = act_lane[r];
        end
    endgenerate

    // ---- the array itself ----
    wire [N*PSUM_WIDTH-1:0] psum_col_out;

    pe_array #(.N(N), .ACT_WIDTH(ACT_WIDTH), .PSUM_WIDTH(PSUM_WIDTH)) u_array (
        .clk(clk), .rst(rst), .pipe_en(pipe_en),
        .weight_load(state == S_LOAD),
        .weight_col_in(s_axis_weight_tdata),
        .act_row_in(act_row_in),
        .psum_col_out(psum_col_out)
    );

    // ---- output deskew (column c delayed by (N-1-c) cycles) ----
    wire signed [PSUM_WIDTH-1:0] psum_deskewed [0:N-1];

    genvar c;
    generate
        for (c = 0; c < N; c = c + 1) begin : DESKEW
            localparam DELAY = N - 1 - c;
            wire signed [PSUM_WIDTH-1:0] raw = psum_col_out[c*PSUM_WIDTH +: PSUM_WIDTH];
            if (DELAY == 0) begin : NO_DELAY
                assign psum_deskewed[c] = raw;
            end else begin : DELAY_STAGE
                reg signed [PSUM_WIDTH-1:0] sr [0:DELAY-1];
                integer k;
                always @(posedge clk) begin
                    if (rst) begin
                        for (k = 0; k < DELAY; k = k + 1) sr[k] <= {PSUM_WIDTH{1'b0}};
                    end else if (pipe_en) begin
                        sr[0] <= raw;
                        for (k = 1; k < DELAY; k = k + 1) sr[k] <= sr[k-1];
                    end
                end
                assign psum_deskewed[c] = sr[DELAY-1];
            end
        end
    endgenerate

    // ---- quantize Q18.16 -> Q8.8: round-half-away-from-zero, saturate ----
    // Widths declared at full PSUM_WIDTH throughout (rather than a
    // narrowed intermediate) specifically to avoid a literal-overflow
    // trap: a bare 16'sd32768 doesn't fit a 16-bit signed literal (max
    // is 32767) and silently wraps to -32768, which would have made the
    // "saturate low" threshold quietly become +32768 instead of -32768.
    localparam signed [PSUM_WIDTH-1:0] Q88_MAX_RAW =  34'sd32767; // +127.99609375
    localparam signed [PSUM_WIDTH-1:0] Q88_MIN_RAW = -34'sd32768; // -128.0

    function signed [ACT_WIDTH-1:0] quantize;
        input signed [PSUM_WIDTH-1:0] wide;
        reg signed [PSUM_WIDTH-1:0] shifted;
        begin
            shifted = (wide + (1 <<< 7)) >>> 8;
            if (shifted > Q88_MAX_RAW)
                quantize = 16'sd32767;
            else if (shifted < Q88_MIN_RAW)
                quantize = 16'sh8000; // -32768 as a direct bit pattern -- unary
                                      // minus on a 16-bit 32768 literal hits the
                                      // exact same overflow trap Q88_MIN_RAW's
                                      // comment above warns about
            else
                quantize = shifted[ACT_WIDTH-1:0];
        end
    endfunction

    wire [N*ACT_WIDTH-1:0] result_tdata_comb;
    genvar q;
    generate
        for (q = 0; q < N; q = q + 1) begin : QUANT
            assign result_tdata_comb[q*ACT_WIDTH +: ACT_WIDTH] = quantize(psum_deskewed[q]);
        end
    endgenerate

    // ---- valid/last tracking: beat consumed at cycle t -> result valid
    // at cycle t+LATENCY. A single shared shift register is enough
    // because every stage (skew, array, deskew) shares the same pipe_en. ----
    reg [LATENCY-1:0] valid_sr;
    reg [LATENCY-1:0] last_sr;

    always @(posedge clk) begin
        if (rst) begin
            valid_sr <= {LATENCY{1'b0}};
            last_sr  <= {LATENCY{1'b0}};
        end else if (pipe_en) begin
            valid_sr <= {valid_sr[LATENCY-2:0], act_fire};
            last_sr  <= {last_sr[LATENCY-2:0], act_fire && s_axis_act_tlast};
        end
    end

    assign m_axis_result_tvalid = valid_sr[LATENCY-1];
    assign m_axis_result_tlast  = last_sr[LATENCY-1];

    // psum_deskewed (and therefore result_tdata_comb) is already fully
    // registered/pipelined -- it reflects the beat consumed LATENCY
    // cycles ago, exactly matching valid_sr's timing. An extra register
    // here would double-delay the data relative to tvalid by one cycle.
    assign m_axis_result_tdata = result_tdata_comb;
endmodule
