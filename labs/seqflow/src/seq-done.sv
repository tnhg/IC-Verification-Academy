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

  // A one-word ready/valid sink. The monitor records only accepted transfers.
  bit clk, valid, ready;
  logic [7:0] payload;
  int unsigned accepted, accept_ns;
  logic [7:0] observed;
  always #5ns clk = ~clk;
  initial #30ns ready = 1;
  always @(posedge clk) begin
    if (valid && !ready) $display("STALL ns=%0d", $time);
    if (valid && ready) begin
      accepted++;
      accept_ns = $time;
      observed = payload;
      $display("ACCEPT ns=%0d data=%02h", $time, observed);
    end
  end

  class one_request extends uvm_sequence #(packet);
    int unsigned finish_ns, seen_at_return;
    function new();
      super.new("one_request");
    endfunction
    task body();
      packet p = new();
      start_item(p);
      p.data = 'h5a;
      finish_item(p);
      finish_ns = $time;
      seen_at_return = accepted;
      $display("RETURN ns=%0d accepted=%0d", finish_ns, seen_at_return);
    endtask
  endclass

  class pull_driver extends uvm_driver #(packet);
    bit retired;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    task run_phase(uvm_phase phase);
      bit early = $test$plusargs("FAULT");
      seq_item_port.get_next_item(req);
      @(negedge clk);
      payload = req.data;
      valid = 1;
      $display("DRIVE ns=%0d data=%02h", $time, payload);
      if (early) seq_item_port.item_done();
      do @(posedge clk); while (!ready);
      @(negedge clk);
      valid = 0;
      if (!early) seq_item_port.item_done();
      retired = 1;
    endtask
  endclass

  class done_test extends uvm_test;
    `uvm_component_utils(done_test)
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
      one_request seq = new();
      phase.raise_objection(this);
      seq.start(sqr);
      // Keep observing the pins even if the sequence returned too soon.
      wait (drv.retired);
      if (accepted != 1 || observed !== 'h5a)
        `uvm_fatal("PIN_CHECK", "expected one accepted word 5a")
      $display("RESULT finish_ns=%0d accept_ns=%0d seen_at_return=%0d",
               seq.finish_ns, accept_ns, seq.seen_at_return);
      if (seq.seen_at_return != 1 || seq.finish_ns < accept_ns)
        `uvm_error("EARLY_DONE", "finish_item returned before pin acceptance")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("done_test");
  initial #100ns $fatal(1, "WATCHDOG sequence did not finish");
endmodule
