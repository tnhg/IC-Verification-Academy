`timescale 1ns / 1ps

// Runtime AMBA AXI4-Lite protocol checker (compatible with Icarus Verilog -g2012 and Verilator)
module axi4l_protocol_checker #(
    parameter integer ADDR_WIDTH = 8
) (
    input logic                  aclk,
    input logic                  aresetn,

    input logic [ADDR_WIDTH-1:0] awaddr,
    input logic [2:0]            awprot,
    input logic                  awvalid,
    input logic                  awready,

    input logic [31:0]           wdata,
    input logic [3:0]            wstrb,
    input logic                  wvalid,
    input logic                  wready,

    input logic [1:0]            bresp,
    input logic                  bvalid,
    input logic                  bready,

    input logic [ADDR_WIDTH-1:0] araddr,
    input logic [2:0]            arprot,
    input logic                  arvalid,
    input logic                  arready,

    input logic [31:0]           rdata,
    input logic [1:0]            rresp,
    input logic                  rvalid,
    input logic                  rready,

    output integer               error_count
);

    logic                  aw_prev_stall;
    logic [ADDR_WIDTH-1:0] awaddr_prev;
    logic [2:0]            awprot_prev;

    logic                  w_prev_stall;
    logic [31:0]           wdata_prev;
    logic [3:0]            wstrb_prev;

    logic                  b_prev_stall;
    logic [1:0]            bresp_prev;

    logic                  ar_prev_stall;
    logic [ADDR_WIDTH-1:0] araddr_prev;
    logic [2:0]            arprot_prev;

    logic                  r_prev_stall;
    logic [31:0]           rdata_prev;
    logic [1:0]            rresp_prev;

    integer err_cnt;
    assign error_count = err_cnt;

    task automatic fail(input string msg);
        err_cnt = err_cnt + 1;
        $display("[AXI4L-CHK FAIL] t=%0t: %s", $time, msg);
    endtask

    initial begin
        err_cnt       = 0;
        aw_prev_stall = 1'b0;
        w_prev_stall  = 1'b0;
        b_prev_stall  = 1'b0;
        ar_prev_stall = 1'b0;
        r_prev_stall  = 1'b0;
        awaddr_prev   = '0;
        awprot_prev   = '0;
        wdata_prev    = '0;
        wstrb_prev    = '0;
        bresp_prev    = '0;
        araddr_prev   = '0;
        arprot_prev   = '0;
        rdata_prev    = '0;
        rresp_prev    = '0;
    end

    always @(posedge aclk) begin
        if (!aresetn) begin
            aw_prev_stall <= 1'b0;
            w_prev_stall  <= 1'b0;
            b_prev_stall  <= 1'b0;
            ar_prev_stall <= 1'b0;
            r_prev_stall  <= 1'b0;
        end else begin
            // No unknown (X/Z) values on handshake outputs
            if (^awready === 1'bx) fail("awready is X/Z");
            if (^wready  === 1'bx) fail("wready is X/Z");
            if (^bvalid  === 1'bx) fail("bvalid is X/Z");
            if (^arready === 1'bx) fail("arready is X/Z");
            if (^rvalid  === 1'bx) fail("rvalid is X/Z");

            // AXI4-Lite forbids EXOKAY (2'b01)
            if (bvalid && (bresp === 2'b01)) fail("bresp is EXOKAY (illegal in AXI4-Lite)");
            if (rvalid && (rresp === 2'b01)) fail("rresp is EXOKAY (illegal in AXI4-Lite)");

            // No X/Z on valid response/read payloads
            if (bvalid && (^bresp === 1'bx)) fail("bresp is X/Z while bvalid=1");
            if (rvalid && (^rresp === 1'bx)) fail("rresp is X/Z while rvalid=1");
            if (rvalid && (^rdata === 1'bx)) fail("rdata is X/Z while rvalid=1");

            // AW stability
            if (aw_prev_stall) begin
                if (!awvalid)             fail("awvalid dropped before awready");
                if (awaddr !== awaddr_prev) fail("awaddr changed while stalled");
                if (awprot !== awprot_prev) fail("awprot changed while stalled");
            end
            aw_prev_stall <= awvalid && !awready;
            awaddr_prev   <= awaddr;
            awprot_prev   <= awprot;

            // W stability
            if (w_prev_stall) begin
                if (!wvalid)            fail("wvalid dropped before wready");
                if (wdata !== wdata_prev) fail("wdata changed while stalled");
                if (wstrb !== wstrb_prev) fail("wstrb changed while stalled");
            end
            w_prev_stall <= wvalid && !wready;
            wdata_prev   <= wdata;
            wstrb_prev   <= wstrb;

            // B stability
            if (b_prev_stall) begin
                if (!bvalid)            fail("bvalid dropped before bready");
                if (bresp !== bresp_prev) fail("bresp changed while stalled");
            end
            b_prev_stall <= bvalid && !bready;
            bresp_prev   <= bresp;

            // AR stability
            if (ar_prev_stall) begin
                if (!arvalid)             fail("arvalid dropped before arready");
                if (araddr !== araddr_prev) fail("araddr changed while stalled");
                if (arprot !== arprot_prev) fail("arprot changed while stalled");
            end
            ar_prev_stall <= arvalid && !arready;
            araddr_prev   <= araddr;
            arprot_prev   <= arprot;

            // R stability
            if (r_prev_stall) begin
                if (!rvalid)            fail("rvalid dropped before rready");
                if (rdata !== rdata_prev) fail("rdata changed while stalled");
                if (rresp !== rresp_prev) fail("rresp changed while stalled");
            end
            r_prev_stall <= rvalid && !rready;
            rdata_prev   <= rdata;
            rresp_prev   <= rresp;
        end
    end

endmodule
