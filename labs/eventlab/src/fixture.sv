`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class stamp extends uvm_object;
    bit [7:0] data;
    function new(bit [7:0] value);
      super.new("stamp");
      data = value;
    endfunction
  endclass

  class event_test extends uvm_test;
    `uvm_component_utils(event_test)
    uvm_event irq;
    bit fault;
    bit overdue;
    int pulses, wakes, reads;
    time woke_at;
    bit [7:0] first, last;

    function new(string name, uvm_component parent);
      super.new(name, parent);
      irq = new("irq");
    endfunction

    // Every call publishes a distinct object. No later mutation of its fields.
    function void emit(bit [7:0] value);
      stamp s = new(value);
      pulses++;
      $display("EVT_PULSE ns=%0d n=%0d data=%02h", $time, pulses, value);
      irq.trigger(s);
    endfunction

    function bit [7:0] latest();
      stamp s;
      if (!$cast(s, irq.get_trigger_data()) || s == null)
        `uvm_fatal("NO_DATA", "a published stamp is required")
      return s.data;
    endfunction

    function void sample(bit [7:0] value);
      reads++;
      if (reads == 1) first = value;
      last = value;
      $display("EVT_READ ns=%0d n=%0d data=%02h", $time, reads, value);
    endfunction

    task after_wake();
      woke_at = $time;
      wakes++;
      $display("EVT_WAKE ns=%0d n=%0d", $time, wakes);
      // Let the trigger function complete before reading its payload.
      #1ns;
      sample(latest());
    endtask

    `include "evt-slice.sv"
    `include "evt-data.sv"
    `include "evt-reset.sv"

    task run_phase(uvm_phase phase);
      string scenario;
      bit good;
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("CASE", "missing case")
      fault = $test$plusargs("FAULT");
      $display("EVT_BEGIN ns=%0d case=%s fault=%0d", $time, scenario, fault);
      case (scenario)
        "evt-slice": begin
          check_slice();
          good = wakes == 1 && woke_at == 5 && !overdue && reads == 1 && first == 8'ha5;
        end
        "evt-data": begin
          check_data();
          good = wakes == 0 && reads == 2 && first == 8'ha5 && last == 8'h3c;
        end
        "evt-reset": begin
          check_reset();
          good = wakes == 1 && woke_at == 15 && reads == 1 && first == 8'h3c;
        end
        default: `uvm_fatal("CASE", "unknown case")
      endcase
      $display("RESULT pulses=%0d wakes=%0d reads=%0d first=%02h last=%02h overdue=%0d end_ns=%0d",
               pulses, wakes, reads, first, last, overdue, $time);
      if (pulses != 2 || !good)
        `uvm_error("EVT_CHECK", $sformatf("unexpected timing or payload for %s", scenario))
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("event_test");
  initial #100ns $fatal(1, "WATCHDOG unfinished event scenario");
endmodule
