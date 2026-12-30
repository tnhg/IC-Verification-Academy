`timescale 1ns/1ps
// Count the four coverage events in the upstream fifo_sva.sv also in
// simulators without cover property support. Never drive the design.
module lab_probe;
  `define F tb_top.dut
  bit prev_full = 0, prev_empty = 1;
  int fill, blocked, drain, ignored;
  always @(posedge tb_top.wclk) if (`F.wrst_n) begin
    if ($isunknown({`F.wfull, `F.winc})) $fatal(1, "PROBE_FAIL unknown write controls");
    if (`F.wfull && !prev_full) fill++;
    if (`F.wfull && `F.winc) blocked++;
    if (!`F.wfull && `F.winc && $isunknown(`F.wdata)) $fatal(1, "PROBE_FAIL unknown write");
    prev_full = `F.wfull;
  end
  always @(posedge tb_top.rclk) if (`F.rrst_n) begin
    if ($isunknown({`F.rempty, `F.rinc})) $fatal(1, "PROBE_FAIL unknown read controls");
    if (`F.rempty && !prev_empty) drain++;
    if (`F.rempty && `F.rinc) ignored++;
    if (!`F.rempty && `F.rinc && $isunknown(`F.rdata)) $fatal(1, "PROBE_FAIL unknown read");
    prev_empty = `F.rempty;
  end
  final $display("FIFO_CHECK fill=%0d blocked=%0d drain=%0d ignored=%0d", fill, blocked, drain, ignored);
  `undef F
endmodule
