`timescale 1ns/1ps
// Capture the actual 12-bit frames without peeking at UVM transactions.
// In this design SS is active HIGH. Read data returns on MISO, MSB first.
module lab_probe;
  `define S tb_top.spi_if_i
  `define G tb_top.gpio_if_i
  `define IRQ tb_top.irq_if_i.interrupt

  bit [7:0] regs[0:7];
  logic [11:0] mosi, miso;
  logic [7:0] expected;
  int frames, reads, writes, masked, enabled, clears;
  bit active;
  logic [2:0] addr;
  logic [7:0] gpio_before;
  logic irq_at_start;

  initial forever begin
    wait (`S.ss === 1'b1);
    active = 1;
    irq_at_start = `IRQ;
    for (int i = 11; i >= 0; --i) begin
      @(posedge `S.sclk);
      if (`S.ss !== 1'b1) $fatal(1, "PROBE_FAIL truncated SPI frame");
      mosi[i] = `S.mosi;
      miso[i] = `S.miso;
    end
    @(negedge `S.ss);
    if ($isunknown(mosi)) $fatal(1, "PROBE_FAIL unknown SPI command");
    addr = mosi[10:8];
    frames++;
    if (!mosi[11]) begin
      writes++;
      if (addr inside {0,2,3,4,5}) regs[addr] = mosi[7:0];
      if (addr == 5) gpio_before = `G.gpio_in;
    end else begin
      reads++;
      expected = regs[addr];
      if (addr == 1) begin
        expected = `G.gpio_in & regs[4];
        if (regs[4] == 0) masked++; else enabled++;
      end
      if (addr == 6 && regs[5] != 0) begin
        // basic_test makes a single GPIO change with stable masks between
        // IRQ enable and status read. The audit verifies that precondition.
        expected = (gpio_before ^ `G.gpio_in) & regs[4] & regs[5];
        if ($isunknown(expected) || expected == 0)
          $fatal(1, "PROBE_FAIL expected one enabled GPIO transition");
        if (miso[7:0] !== expected)
          $fatal(1, "PROBE_FAIL IRQ bitmap expected=%02h actual=%02h", expected, miso[7:0]);
        if (irq_at_start !== 1'b1 || `IRQ !== 1'b0)
          $fatal(1, "PROBE_FAIL IRQ must be high at frame start and cleared by frame end");
        $display("IRQ_BITMAP before=%02h after=%02h input_en=%02h int_en=%02h expected=%02h actual=%02h",
                 gpio_before, `G.gpio_in, regs[4], regs[5], expected, miso[7:0]);
        clears++;
      end else if (miso[7:0] !== expected || $isunknown(expected)) begin
        $fatal(1, "PROBE_FAIL read addr=%h expected=%h actual=%h", addr, expected, miso[7:0]);
      end
    end
    if (`G.gpio_out !== regs[0] || `G.gpio_pd !== regs[2] || `G.gpio_pu !== regs[3])
      $fatal(1, "PROBE_FAIL output pins differ from SPI writes");
    if (frames <= 14) $display("SPI_TRACE frame=%0d read=%b addr=%h value=%02h",
                              frames, mosi[11], addr, mosi[11] ? miso[7:0] : mosi[7:0]);
    active = 0;
  end
  final $display("SPI_CHECK n=%0d reads=%0d writes=%0d masked=%0d enabled=%0d clears=%0d pending=%0d",
                 frames, reads, writes, masked, enabled, clears, active);
  `undef S
  `undef G
  `undef IRQ
endmodule
