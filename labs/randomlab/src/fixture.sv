`timescale 1ns/1ps
interface wire_if(input bit clk);
  bit valid;
  logic [7:0] data;
endinterface

module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  bit clk;
  always #5ns clk = ~clk;
  wire_if link(clk);

  class packet extends uvm_sequence_item;
    `uvm_object_utils(packet)
    rand bit [7:0] data;
    constraint printable { data >= 8'h20; data <= 8'h7e; }
    bit ready;

    function new(string name="packet");
      super.new(name);
      data = 8'h0d;
    endfunction

    function void pre_randomize();
      ready = 0;
      $display("RND_PRE ns=%0d data=%02h ready=%0d", $time, data, ready);
    endfunction

    function void post_randomize();
      ready = 1;
      $display("RND_POST ns=%0d data=%02h ready=%0d", $time, data, ready);
    endfunction
  endclass

  class byte_seq extends uvm_sequence #(packet);
    bit fault;
    function new(string name="bytes");
      super.new(name);
      fault = $test$plusargs("FAULT");
    endfunction

    task pre_do(bit is_item);
      $display("RND_GRANT ns=%0d item=%0d", $time, is_item);
    endtask

    function void mid_do(uvm_sequence_item this_item);
      packet p;
      if (!$cast(p, this_item)) `uvm_fatal("CAST", "packet expected")
      $display("RND_MID ns=%0d before=%02h after=%02h", $time, p.data, p.data);
    endfunction

    function void post_do(uvm_sequence_item this_item);
      $display("RND_DONE ns=%0d", $time);
    endfunction
  endclass

  `include "rnd-guard.sv"
  `include "rnd-macro.sv"
  `include "rnd-hook.sv"

  class byte_driver extends uvm_driver #(packet);
    virtual wire_if vif;
    int taken, invalid;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    task run_phase(uvm_phase phase);
      forever begin
        seq_item_port.get_next_item(req);
        taken++;
        if (!req.ready) invalid++;
        $display("RND_DRIVE ns=%0d data=%02h ready=%0d n=%0d", $time, req.data, req.ready, taken);
        vif.data = req.data;
        vif.valid = 1;
        @(negedge vif.clk);
        vif.valid = 0;
        seq_item_port.item_done();
      end
    endtask
  endclass

  // No sequence handle or ready flag enters this monitor.
  class byte_monitor extends uvm_monitor;
    virtual wire_if vif;
    int hits;
    bit [7:0] last;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    task run_phase(uvm_phase phase);
      forever begin
        @(posedge vif.clk);
        if (vif.valid) begin
          if ($isunknown(vif.data)) `uvm_fatal("UNKNOWN", "unknown data")
          hits++;
          last = vif.data;
          $display("RND_PIN ns=%0d data=%02h n=%0d", $time, last, hits);
        end
      end
    endtask
  endclass

  class random_test extends uvm_test;
    `uvm_component_utils(random_test)
    uvm_sequencer #(packet) sqr;
    byte_driver drv;
    byte_monitor mon;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      sqr = new("sqr", this);
      drv = new("drv", this);
      mon = new("mon", this);
      drv.vif = link;
      mon.vif = link;
    endfunction
    function void connect_phase(uvm_phase phase);
      drv.seq_item_port.connect(sqr.seq_item_export);
    endfunction
    task run_phase(uvm_phase phase);
      string scenario;
      byte_seq stimulus;
      guard_seq guard;
      macro_seq action;
      hook_seq hook;
      bit [7:0] target;
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("CASE", "missing case")
      case (scenario)
        "rnd-guard": begin guard = new(); stimulus = guard; target = 8'h34; end
        "rnd-macro": begin action = new(); stimulus = action; target = 8'h3c; end
        "rnd-hook":  begin hook = new(); stimulus = hook; target = 8'h52; end
        default: `uvm_fatal("CASE", "unknown case")
      endcase
      $display("RND_BEGIN ns=%0d case=%s fault=%0d target=%02h", $time, scenario, stimulus.fault, target);
      #1ns;
      stimulus.start(sqr);
      // Observe one more complete sampling edge, even after a blocked request.
      @(posedge clk);
      #1ns;
      $display("RESULT taken=%0d invalid=%0d hits=%0d last=%02h end_ns=%0d",
               drv.taken, drv.invalid, mon.hits, mon.last, $time);
      if (drv.taken != 1 || drv.invalid != 0 || mon.hits != 1 || mon.last != target)
        `uvm_error("RND_CHECK", $sformatf("expected one solved transfer of %02h", target))
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("random_test");
  initial #100ns $fatal(1, "WATCHDOG no completed check");
endmodule
