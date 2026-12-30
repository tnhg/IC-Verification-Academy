`timescale 1ns/1ps
// Reuse the platform's tested ALU copy, its interface and both monitors.
// All deliberate defects are confined to this classroom test.
module review;
  import uvm_pkg::*;
  import alu_pkg::*;
  `include "uvm_macros.svh"
  logic clk = 0, reset_n = 0;
  always #5 clk = ~clk;
  alu_if bus(clk, reset_n);
  alu dut(bus.dut);

  class release_test extends uvm_test;
    `uvm_component_utils(release_test)
    command_monitor commands;
    result_monitor results;
    uvm_tlm_analysis_fifo #(command_t) issued;
    uvm_tlm_analysis_fifo #(result_t) retired;
    alu_op_e sampled_op;
    int checked, mismatches;
    bit [3:0] seen;

    covergroup operations;
      option.per_instance = 1;
      op: coverpoint sampled_op {
        bins add_op = {OP_ADD};
        bins and_op = {OP_AND};
        bins xor_op = {OP_XOR};
        bins mul_op = {OP_MUL};
      }
    endgroup

    function new(string name, uvm_component parent);
      super.new(name, parent);
      operations = new();
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      commands = new("commands", this);
      results = new("results", this);
      issued = new("issued", this);
      retired = new("retired", this);
    endfunction

    function void connect_phase(uvm_phase phase);
      commands.ap.connect(issued.analysis_export);
      results.ap.connect(retired.analysis_export);
    endfunction

    function result_t predict(command_t cmd);
      case (cmd.op)
        OP_ADD: return {8'b0, cmd.a} + {8'b0, cmd.b};
        OP_AND: return {8'b0, cmd.a & cmd.b};
        OP_XOR: return {8'b0, cmd.a ^ cmd.b};
        OP_MUL: return {8'b0, cmd.a} * {8'b0, cmd.b};
        default: return 'x;
      endcase
    endfunction

    function void compare_one(int tag, command_t cmd, result_t actual);
      result_t expected;
      expected = predict(cmd);
      checked++;
      $display("COMPARE index=%0d id=%0d expected=%04h actual=%04h", checked, tag, expected, actual);
      if (actual !== expected) begin
        mismatches++;
        `uvm_error("ALU_DIFF", $sformatf("id=%0d expected=%04h actual=%04h", tag, expected, actual))
      end
    endfunction

    task run_phase(uvm_phase phase);
      int plan;
      command_t requested, observed;
      result_t answer;
      phase.raise_objection(this);
      if (!$value$plusargs("PLAN=%d", plan) || plan < 1 || plan > 6)
        `uvm_fatal("PLAN", "need PLAN=1..6")
      $display("PLAN run=%0d target=8 operations=4", plan);
      repeat (2) @(negedge clk);
      reset_n = 1;
      @(negedge clk);
      for (int id = 1; id <= 8; id++) begin
        requested.op = alu_op_e'((id-1) % 4);
        if (plan == 4 && requested.op == OP_MUL) requested.op = OP_XOR;
        requested.a = 230 + id;
        requested.b = 17 + 3*id;
        bus.cmd = requested;
        bus.start = 1;
        @(negedge clk);
        bus.start = 0;
        if (requested.op == OP_MUL) repeat (2) @(negedge clk);
        @(negedge clk);
        // Both monitors sampled on preceding positive edges.
        if (issued.used()!=1 || retired.used()!=1)
          `uvm_fatal("MONITOR", "missing or extra transaction")
        if (!issued.try_get(observed) || !retired.try_get(answer))
          `uvm_fatal("MONITOR", "missing item")
        if (observed !== requested || $isunknown(answer) || answer !== predict(requested))
          `uvm_fatal("PIN", "unexpected command or pin result")
        sampled_op = observed.op;
        operations.sample();
        seen[sampled_op] = 1;
        $display("OBS ns=%0d id=%0d op=%0d a=%02h b=%02h pin=%04h mask=%04b coverage=%0.1f",
                 $time, id, observed.op, observed.a, observed.b, answer, seen, operations.get_inst_coverage());
        // A recorder can silently skip or duplicate a comparison.
        if (!((plan == 3 || plan == 6) && id == 7))
          compare_one(id, observed, (plan == 5 && id == 7) ? (answer ^ 16'h1) : answer);
        if (plan == 6 && id == 6) compare_one(id, observed, answer);
        if (plan == 1 && id == 5)
          `uvm_fatal("ABORT", "stopped after response 5")
      end
      $display("CLOSE received=8 checked=%0d mismatches=%0d pending=%0d", checked, mismatches,
               issued.used()+retired.used());
      phase.drop_objection(this);
    endtask
  endclass

  initial begin
    uvm_config_db #(virtual alu_if)::set(null, "*", "aluif", bus);
    run_test("release_test");
  end
  initial begin
    #1000;
    $fatal(1, "review timeout");
  end
endmodule
