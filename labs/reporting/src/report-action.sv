`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class action_test extends uvm_test;
    `uvm_component_utils(action_test)
    uvm_report_server server;
    int info_before;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void snapshot(int step);
      $display("SAMPLE step=%0d id_count=%0d info_delta=%0d quit=%0d limit=%0d",
               step, server.get_id_count("EVENT"),
               server.get_severity_count(UVM_INFO) - info_before,
               server.get_quit_count(), server.get_max_quit_count());
    endfunction

    task run_phase(uvm_phase phase);
      phase.raise_objection(this);
      server = uvm_report_server::get_server();
      server.set_max_quit_count(0);
      info_before = server.get_severity_count(UVM_INFO);

      set_report_id_action("EVENT", UVM_DISPLAY);
      `uvm_info("EVENT", "display only", UVM_LOW)
      snapshot(1);

      set_report_id_action("EVENT", UVM_COUNT);
      `uvm_info("EVENT", "count with no quit limit", UVM_LOW)
      snapshot(2);

      server.set_max_quit_count(4);
      if ($test$plusargs("FAULT")) set_report_id_action("EVENT", UVM_NO_ACTION);
      `uvm_info("EVENT", "count with a quit limit", UVM_LOW)
      snapshot(3);

      $display("RESULT id_count=%0d info_delta=%0d quit=%0d",
               server.get_id_count("EVENT"),
               server.get_severity_count(UVM_INFO) - info_before, server.get_quit_count());
      // Keep the checker itself from changing the quit counter.
      set_report_id_action("ACTION_GUARD", UVM_DISPLAY);
      if (server.get_id_count("EVENT") != 3 || server.get_quit_count() != 1)
        `uvm_error("ACTION_GUARD", "third report did not reach COUNT")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("action_test");
endmodule
