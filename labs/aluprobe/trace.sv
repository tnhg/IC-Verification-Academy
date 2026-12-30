`timescale 1ns/1ps
// This observer never writes DUT, interface, testbench or primary checker state.
module first_commands;
  import alu_pkg::*;
  `define pins alu_tb_top.aluif
  int started, returned;
  bit outstanding;
  command_t captured;
  always @(posedge alu_tb_top.clk) begin
    if (alu_tb_top.reset_n && !outstanding && `pins.start) begin
      captured = `pins.cmd;
      outstanding = 1;
      started++;
      if (started <= 5)
        $display("PIN_REQ ns=%0d id=%0d op=%0d a=%0d b=%0d", $time, started,
                 captured.op, captured.a, captured.b);
    end
    // This is the same edge at which the original checker evaluates done.
    if (alu_tb_top.reset_n && `pins.done) outstanding = 0;
  end

  // Observe the settled output half a cycle earlier than the fatal comparison.
  always @(negedge alu_tb_top.clk) begin
    if (alu_tb_top.reset_n && outstanding && `pins.done) begin
      returned++;
      if (returned <= 5)
        $display("PIN_RES ns=%0d id=%0d done=%b result=%04h", $time, started,
                 `pins.done, `pins.res);
    end
  end
  final $display("PIN_TOTAL accepted=%0d returned=%0d",started,returned);
  `undef pins
endmodule
