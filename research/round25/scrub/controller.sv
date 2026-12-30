// Teaching adapter for one registered SRAM read, one write port and one pending repair.
// A host write is always accepted. An open maintenance slot can be retried.
// The sequencer issues a new scan only when busy=0. It serializes reads and writes.
module controller #(
    parameter integer BUG = 0  // 1: copy a double error, 2: retain a stale entry, 3: steal a write
) (
    input wire clk, rst_n,
    input wire scan,
    input wire [3:0] scan_addr,
    input wire rd_valid, rd_corrected, rd_uncorrectable,
    input wire [31:0] rd_data,
    input wire host_we,
    input wire [3:0] host_addr,
    input wire [31:0] host_data,
    input wire slot,
    output wire busy, enqueue, writeback,
    output reg pending,
    output wire wr_en,
    output wire [3:0] wr_addr,
    output wire [31:0] wr_data
);
    timeunit 1ns;
    timeprecision 1ps;
    reg waiting;
    reg [3:0] response_addr, repair_addr;
    reg [31:0] repair_data;

    wire host_at_response = host_we && host_addr == response_addr;
    wire host_at_pending  = host_we && host_addr == repair_addr;
    wire eligible = (rd_corrected && !rd_uncorrectable)
                    || (BUG == 1 && rd_uncorrectable);

    assign busy = waiting || pending;
    assign enqueue = waiting && rd_valid && eligible && !host_at_response;
    assign writeback = rst_n && pending && slot
                       && (!host_we || (BUG == 3 && host_at_pending));
    assign wr_en = rst_n && (host_we || writeback);
    assign wr_addr = writeback ? repair_addr : host_we ? host_addr : 4'd0;
    assign wr_data = writeback ? repair_data : host_we ? host_data : 32'd0;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            waiting <= 0;
            pending <= 0;
            response_addr <= 0;
            repair_addr <= 0;
            repair_data <= 0;
        end else begin
            waiting <= scan;
            if (scan)
                response_addr <= scan_addr;
            // A write to a different address defers the repair. A matching write cancels it.
            if (writeback || (host_at_pending && BUG != 2))
                pending <= 0;
            if (enqueue) begin
                pending <= 1;
                repair_addr <= response_addr;
                repair_data <= rd_data;
            end
        end
    end
endmodule
