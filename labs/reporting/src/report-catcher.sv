`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class expected_only extends uvm_report_catcher;
    int unsigned demoted, caught;
    function new();
      super.new("expected_only");
    endfunction

    virtual function action_e catch();
      if (get_id() != "COMPARE" || get_severity() != UVM_ERROR) return THROW;
      // Preserve evidence even for a report that will never reach the server.
      if (get_message() == "step=1 expected=3c actual=3d") begin
        demoted++;
        $display("CATCH demote %s", get_message());
        set_severity(UVM_INFO);
        return THROW;
      end
      if (get_message() == "step=2 expected=44 actual=45") begin
        caught++;
        $display("CATCH consume %s", get_message());
        return CAUGHT;
      end
      // An unexpected mismatch with the same ID must still fail.
      return THROW;
    endfunction
  endclass

  class catcher_test extends uvm_test;
    `uvm_component_utils(catcher_test)
    uvm_report_server server;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void compare_word(int step, bit [7:0] expected, actual);
      if (expected != actual) begin
        `uvm_error("COMPARE", $sformatf("step=%0d expected=%02h actual=%02h",
                                        step, expected, actual))
      end
      $display("SAMPLE step=%0d expected=%02h actual=%02h id_count=%0d errors=%0d",
               step, expected, actual, server.get_id_count("COMPARE"),
               server.get_severity_count(UVM_ERROR));
    endfunction

    task run_phase(uvm_phase phase);
      expected_only policy;
      phase.raise_objection(this);
      server = uvm_report_server::get_server();
      server.set_max_quit_count(4);
      policy = new();
      uvm_report_cb::add(this, policy);
      compare_word(1, 'h3c, 'h3d);
      compare_word(2, 'h44, 'h45);
      compare_word(3, 'h70, $test$plusargs("FAULT") ? 'h71 : 'h70);
      uvm_report_cb::delete(this, policy);

      $display("RESULT demoted=%0d caught=%0d id_count=%0d errors=%0d quit=%0d",
               policy.demoted, policy.caught, server.get_id_count("COMPARE"),
               server.get_severity_count(UVM_ERROR), server.get_quit_count());
      if (policy.demoted != 1 || policy.caught != 1)
        `uvm_error("CATCH_GUARD", "expected exactly one demotion and one consumption")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("catcher_test");
endmodule
