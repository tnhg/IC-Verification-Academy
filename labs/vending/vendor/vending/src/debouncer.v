//------------------------------------------------------------------------------
// Debouncer
// Synchronizes an asynchronous button input with a two-stage F/F chain and
// filters mechanical bouncing using a stable-period counter. 'debounced' is
// the filtered level; 'btn_pulse' is a single-cycle pulse on the filtered
// rising edge, used by the FSM to latch events on the clock.
//------------------------------------------------------------------------------
`timescale 1ns/1ps

module debouncer #(
    parameter CNT_WIDTH = 20   // debounce window = 2^CNT_WIDTH clock cycles
)(
    input  wire clk,
    input  wire rst_n,
    input  wire btn_in,
    output reg  debounced,
    output wire btn_pulse
);

    localparam CNT_MAX = {CNT_WIDTH{1'b1}};

    reg                  sync1, sync2;
    reg  [CNT_WIDTH-1:0] cnt;
    reg                  last;
    reg                  debounced_d;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sync1     <= 1'b0;
            sync2     <= 1'b0;
            last      <= 1'b0;
            debounced <= 1'b0;
            cnt       <= {CNT_WIDTH{1'b0}};
        end else begin
            sync1 <= btn_in;
            sync2 <= sync1;
            if (sync2 != last) begin
                last <= sync2;
                cnt  <= {CNT_WIDTH{1'b0}};
            end else if (cnt == CNT_MAX) begin
                debounced <= sync2;
            end else begin
                cnt <= cnt + 1'b1;
            end
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            debounced_d <= 1'b0;
        else
            debounced_d <= debounced;
    end

    assign btn_pulse = debounced & ~debounced_d;

endmodule
