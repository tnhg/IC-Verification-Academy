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

  class read_pair extends uvm_sequence #(packet);
    int first, second;
    bit [7:0] data1, data2;
    function new();
      super.new("read_pair");
    endfunction
    task body();
      packet p, reply;
      for (int i = 1; i <= 2; i++) begin
        p = new();
        start_item(p);
        p.set_transaction_id(i * 11);
        p.data = i;
        finish_item(p);
      end
      // The consumer wants IDs 11, 22 in this order, regardless of arrival.
      if ($test$plusargs("FAULT")) get_response(reply);
      else get_response(reply, 11);
      first = reply.get_transaction_id();
      data1 = reply.data;
      $display("READ ns=%0d id=%0d data=%02h", $time, first, data1);
      get_response(reply);
      second = reply.get_transaction_id();
      data2 = reply.data;
      $display("READ ns=%0d id=%0d data=%02h", $time, second, data2);
    endtask
  endclass

  class pull_driver extends uvm_driver #(packet);
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    task run_phase(uvm_phase phase);
      packet replies[2];
      for (int i = 0; i < 2; i++) begin
        seq_item_port.get_next_item(req);
        replies[i] = new("reply");
        replies[i].set_id_info(req);
        replies[i].data = 'ha0 + req.data;
        $display("TAKE ns=%0d id=%0d", $time, req.get_transaction_id());
        #1ns;
        // This pipelined driver acknowledges request capture, not the reply.
        seq_item_port.item_done();
      end
      for (int i = 1; i >= 0; i--) begin
        #3ns;
        $display("SEND ns=%0d id=%0d data=%02h", $time,
                 replies[i].get_transaction_id(), replies[i].data);
        seq_item_port.put_response(replies[i]);
      end
    endtask
  endclass

  class id_test extends uvm_test;
    `uvm_component_utils(id_test)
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
      read_pair seq = new();
      phase.raise_objection(this);
      seq.start(sqr);
      $display("RESULT first=%0d/%02h second=%0d/%02h end_ns=%0d",
               seq.first, seq.data1, seq.second, seq.data2, $time);
      if (seq.first != 11 || seq.second != 22 || seq.data1 != 'ha1 || seq.data2 != 'ha2)
        `uvm_error("RESPONSE_ID", "arrival order was mistaken for request order")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("id_test");
  initial #100ns $fatal(1, "WATCHDOG sequence did not finish");
endmodule
