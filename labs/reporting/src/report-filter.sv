`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class filter_test extends uvm_test;
    `uvm_component_utils(filter_test)
    int unsigned checked, matched, mismatched;
    uvm_report_server server;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void compare_word(int step, bit [7:0] expected, actual);
      // The comparison and counters must survive any change to logging.
      checked++;
      if (expected == actual) begin
        matched++;
        `uvm_info("DETAIL", $sformatf("match step=%0d", step), UVM_HIGH)
      end else begin
        mismatched++;
        `uvm_error("DETAIL", $sformatf("mismatch step=%0d", step))
      end
      $display("SAMPLE step=%0d expected=%02h actual=%02h detail_count=%0d",
               step, expected, actual, server.get_id_count("DETAIL"));
    endfunction

    task run_phase(uvm_phase phase);
      phase.raise_objection(this);
      server = uvm_report_server::get_server();
      set_report_verbosity_level(UVM_MEDIUM);
      compare_word(1, 'h11, 'h11);
      set_report_id_verbosity("DETAIL", UVM_HIGH);
      compare_word(2, 'h22, 'h22);
      // This ID-wide action can suppress even a real error.
      set_report_id_action("DETAIL", UVM_NO_ACTION);
      compare_word(3, 'h33, $test$plusargs("FAULT") ? 'h32 : 'h33);

      $display("RESULT checked=%0d matched=%0d mismatched=%0d detail_count=%0d",
               checked, matched, mismatched, server.get_id_count("DETAIL"));
      if (checked != 3 || mismatched != 0 || matched != 3)
        `uvm_error("FILTER_GUARD", "comparison failed despite quiet DETAIL")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("filter_test");
endmodule
