`timescale 1ns/1ps
// Passive companion for the ALU project. Count sampled clock edges,
// not elapsed simulator time. A held start is one operation.
module lab_probe;
  import alu_pkg::*;
  `define ALU alu_tb_top.aluif
  bit busy;
  int wait_left, n, adds, ands, xors, muls;
  int unsigned a, b;
  logic [15:0] expected;

  always @(posedge alu_tb_top.clk) if (alu_tb_top.reset_n) begin
    if ($isunknown({`ALU.start, `ALU.done})) $fatal(1, "PROBE_FAIL unknown handshake");
    if (!busy) begin
      if (`ALU.done) $fatal(1, "PROBE_FAIL unsolicited result");
      if (`ALU.start) begin
        busy = 1;
        if ($isunknown(`ALU.cmd)) $fatal(1, "PROBE_FAIL unknown command");
        a = `ALU.cmd.a;
        b = `ALU.cmd.b;
        if (n<5) $display("AT_REQ ns=%0d id=%0d op=%0d a=%0d b=%0d",$time,n+1,`ALU.cmd.op,a,b);
        wait_left = (`ALU.cmd.op == OP_MUL) ? 3 : 1;
        case (`ALU.cmd.op)
          OP_ADD: begin expected = a + b; adds++; end
          OP_AND: begin expected = a & b; ands++; end
          OP_XOR: begin expected = a ^ b; xors++; end
          OP_MUL: begin expected = a * b; muls++; end
        endcase
      end
    end else begin
      wait_left--;
      if (`ALU.done !== (wait_left == 0)) $fatal(1, "PROBE_FAIL wrong done latency");
      if (`ALU.done) begin
        if (n<5) $display("AT_RES ns=%0d id=%0d done=%b result=%04h",$time,n+1,`ALU.done,`ALU.res);
        if (`ALU.res !== expected) $fatal(1, "PROBE_FAIL expected %h got %h", expected, `ALU.res);
        n++;
        if (n <= 5) $display("ALU_TRACE sample=%0d a=%0d b=%0d result=%0d", n, a, b, `ALU.res);
        busy = 0;
      end
    end
  end
  final $display("ALU_CHECK n=%0d add=%0d and=%0d xor=%0d mul=%0d pending=%0d", n, adds, ands, xors, muls, busy);
  `undef ALU
endmodule
