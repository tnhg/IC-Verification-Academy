`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  typedef bit [7:0] octet;

  class stamp extends uvm_object;
    `uvm_object_utils(stamp)
    octet data;
    function new(string name = "stamp");
      super.new(name);
    endfunction
    virtual function void do_copy(uvm_object rhs);
      stamp other;
      super.do_copy(rhs);
      if (!$cast(other, rhs)) `uvm_fatal("COPY", "stamp required")
      data = other.data;
    endfunction
  endclass

  class tlm_test extends uvm_test;
    `uvm_component_utils(tlm_test)
    uvm_tlm_fifo #(octet) ordered;
    uvm_tlm_fifo #(octet) slot;
    uvm_analysis_port #(stamp) ap;
    uvm_tlm_analysis_fifo #(stamp) seen;
    bit fault;
    int accepted, reads, taken, pending;
    octet first, second;

    function new(string name, uvm_component parent);
      super.new(name, parent);
      ordered = new("ordered", this, 2);
      slot = new("slot", this, 1);
      ap = new("ap", this);
      seen = new("seen", this);
    endfunction

    function void connect_phase(uvm_phase phase);
      super.connect_phase(phase);
      ap.connect(seen.analysis_export);
    endfunction

    function void sample(string api, octet value, bit consumes, int left, bit same = 0);
      reads++;
      if (consumes) taken++;
      if (reads == 1) first = value;
      else second = value;
      $display("TLM_READ ns=%0d api=%s ok=1 data=%02h used=%0d same=%0d",
               $time, api, value, left, same);
    endfunction

    `include "tlm-peek.sv"
    `include "tlm-snapshot.sv"
    `include "tlm-full.sv"

    task run_phase(uvm_phase phase);
      string scenario, tail;
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("CASE", "missing case")
      fault = $test$plusargs("FAULT");
      $display("TLM_BEGIN ns=%0d case=%s fault=%0d", $time, scenario, fault);
      case (scenario)
        "tlm-peek": check_peek();
        "tlm-snapshot": check_snapshot();
        "tlm-full": check_full();
        default: `uvm_fatal("CASE", "unknown case")
      endcase
      tail = "--";
      if (reads >= 2) tail = $sformatf("%02h", second);
      $display("RESULT accepted=%0d reads=%0d taken=%0d pending=%0d first=%02h second=%s end_ns=%0d",
               accepted, reads, taken, pending, first, tail, $time);
      if (accepted != 2 || reads != 2 || taken != 2 || pending != 0 ||
          first != 8'ha5 || second != 8'h3c)
        `uvm_error("TLM_CHECK", $sformatf("wrong count, order or payload for %s", scenario))
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("tlm_test");
  initial #100ns $fatal(1, "WATCHDOG unfinished FIFO scenario");
endmodule
