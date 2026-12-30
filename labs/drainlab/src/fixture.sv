`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class lane extends uvm_component;
    uvm_objection gate;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    virtual task all_dropped(uvm_objection objection, uvm_object source_obj,
                             string description, int count);
      if (objection == gate)
        $display("DRN_ALL ns=%0d at=%s from=%s parent_total=%0d",
                 $time, get_name(), source_obj.get_name(), gate.get_objection_total(get_parent()));
    endtask
  endclass

  class drain_test extends uvm_test;
    `uvm_component_utils(drain_test)
    uvm_objection gate;
    lane a, b;
    string scenario;
    bit fault;
    bit [7:0] pending[$];
    int sent, compared, wrong;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      a = new("A", this);
      b = new("B", this);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("CASE", "missing case")
      fault = $test$plusargs("FAULT");
    endfunction

    function void drain_ns(uvm_component owner, int ns);
      gate.set_drain_time(owner, ns * 1ns);
      $display("DRN_CFG ns=%0d at=%s delay_ns=%0d",
               $time, owner.get_name(), gate.get_drain_time(owner));
    endfunction

    function void edge_log(string action, uvm_component owner);
      $display("DRN_EDGE ns=%0d op=%s at=%s a=%0d b=%0d own=%0d total=%0d",
               $time, action, owner.get_name(), gate.get_objection_count(a),
               gate.get_objection_count(b), gate.get_objection_count(this),
               gate.get_objection_total(this));
    endfunction

    function void send(uvm_component owner, bit [7:0] value);
      gate.raise_objection(owner);
      edge_log("raise", owner);
      pending.push_back(value);
      sent++;
      $display("DRN_SEND ns=%0d id=%0d data=%02h pending=%0d",
               $time, sent, value, pending.size());
    endfunction

    function void release_one(uvm_component owner);
      gate.drop_objection(owner);
      edge_log("drop", owner);
    endfunction

    // A scripted response models the observable tail, independent of objection state.
    function void observe(logic [7:0] data);
      bit [7:0] want;
      if (pending.size() == 0) `uvm_fatal("UNEXPECTED", "response without a request")
      want = pending.pop_front();
      compared++;
      if (data !== want) wrong++;
      $display("DRN_CHECK ns=%0d id=%0d expected=%02h actual=%02h pending=%0d",
               $time, compared, want, data, pending.size());
    endfunction

    virtual task all_dropped(uvm_objection objection, uvm_object source_obj,
                             string description, int count);
      if (objection == gate)
        $display("DRN_TOP ns=%0d from=%s total=%0d pending=%0d",
                 $time, source_obj.get_name(), gate.get_objection_total(this), pending.size());
    endtask

    `include "drn-path.sv"
    `include "drn-overlap.sv"
    `include "drn-rearm.sv"

    task run_phase(uvm_phase phase);
      gate = phase.get_objection();
      a.gate = gate;
      b.gate = gate;
      $display("DRN_BEGIN ns=%0d case=%s fault=%0d", $time, scenario, fault);
      case (scenario)
        "drn-path": check_path();
        "drn-overlap": check_overlap();
        "drn-rearm": check_rearm();
        default: `uvm_fatal("CASE", "unknown case")
      endcase
    endtask

    function void check_phase(uvm_phase phase);
      int planned = (scenario == "drn-path") ? 1 : 2;
      $display("RESULT sent=%0d compared=%0d pending=%0d wrong=%0d end_ns=%0d",
               sent, compared, pending.size(), wrong, $time);
      if (sent != planned || compared != planned || pending.size() != 0 || wrong != 0)
        `uvm_error("DRAIN_CHECK", $sformatf("incomplete or incorrect responses for %s", scenario))
    endfunction
  endclass

  initial run_test("drain_test");
  initial #60ns $fatal(1, "WATCHDOG incomplete drain");
endmodule
