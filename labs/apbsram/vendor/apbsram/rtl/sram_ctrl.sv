// SRAM controller: 1024 x 32-bit memory with a fixed 3-cycle operation latency.
// start    : one-cycle request (the register block only asserts it when idle)
// busy     : high for exactly 3 clock cycles per operation
// done     : high during the last busy cycle; the register block sets DONE from it
module sram_ctrl (
  input  logic        pclk,
  input  logic        presetn,
  input  logic        start,
  input  logic        wr,
  input  logic [9:0]  addr,
  input  logic [31:0] wdata,
  output logic        busy,
  output logic        done,
  output logic [31:0] rdata
);
  logic [31:0] mem [0:1023];
  logic [1:0]  cnt;

  assign done = busy && (cnt == 2'd2);

  // Memory contents are not reset (see spec).
  always_ff @(posedge pclk) begin
    if (done && wr) mem[addr] <= wdata;
  end

  always_ff @(posedge pclk or negedge presetn) begin
    if (!presetn) begin
      busy  <= 1'b0;
      cnt   <= 2'd0;
      rdata <= 32'd0;
    end else if (!busy) begin
      if (start) begin
        busy <= 1'b1;
        cnt  <= 2'd0;
      end
    end else begin
      if (cnt == 2'd2) begin
        busy <= 1'b0;
        cnt  <= 2'd0;
        if (!wr) rdata <= mem[addr];
      end else begin
        cnt <= cnt + 2'd1;
      end
    end
  end
endmodule
