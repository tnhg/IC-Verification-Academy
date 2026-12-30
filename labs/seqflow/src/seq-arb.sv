`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class packet extends uvm_sequence_item;
    bit [7:0] data;
    function new(string name="packet");
      super.new(name);
    endfunction
  endclass

  typedef uvm_sequencer #(packet) packet_sequencer;

  class one_request extends uvm_sequence #(packet);
    int rank;
    function new(string name, int rank);
      super.new(name);
      this.rank = rank;
    endfunction
    task body();
      packet p = new();
      $display("REQUEST ns=%0d rank=%0d", $time, rank);
      start_item(p, rank);
      $display("GRANT ns=%0d rank=%0d", $time, rank);
      p.data = rank;
      finish_item(p);
    endtask
  endclass

  class pull_driver extends uvm_driver #(packet);
    int first, second;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    task run_phase(uvm_phase phase);
      // Wait for both sequences to be eligible before either can win.
      #10ns;
      for (int i = 0; i < 2; i++) begin
        seq_item_port.get_next_item(req);
        if (i == 0) first = req.data;
        else second = req.data;
        $display("TAKE ns=%0d rank=%0d", $time, req.data);
        #1ns;
        seq_item_port.item_done();
      end
    endtask
  endclass

  class arb_test extends uvm_test;
    `uvm_component_utils(arb_test)
    packet_sequencer sqr;
    pull_driver drv;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      sqr = new("sqr", this);
      drv = new("drv", this);
    endfunction

    function void connect_phase(uvm_phase phase);
      drv.seq_item_port.connect(sqr.seq_item_export);
    endfunction

    task run_phase(uvm_phase phase);
      one_request low = new("low", 10);
      one_request high = new("high", 90);
      phase.raise_objection(this);
      if ($test$plusargs("FAULT")) sqr.set_arbitration(UVM_SEQ_ARB_FIFO);
      else sqr.set_arbitration(UVM_SEQ_ARB_STRICT_FIFO);
      if (sqr.get_arbitration() == UVM_SEQ_ARB_STRICT_FIFO) $display("POLICY STRICT_FIFO");
      else $display("POLICY FIFO");
      fork
        begin #1ns; low.start(sqr); end
        begin #2ns; high.start(sqr); end
      join
      $display("RESULT first=%0d second=%0d end_ns=%0d", drv.first, drv.second, $time);
      if (drv.first != 90 || drv.second != 10)
        `uvm_error("ARB_ORDER", "higher priority did not win first")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("arb_test");
  initial #100ns $fatal(1, "WATCHDOG sequence did not finish");
endmodule
