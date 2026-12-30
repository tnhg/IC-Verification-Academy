`timescale 1ns/1ps
// One synchronous write port and a combinational read. No bus protocol.
module cell8(input logic clk, rst_n, valid, wr, input logic [7:0] d, output logic [7:0] q);
  always_ff @(posedge clk)
    if (!rst_n) q <= 0;
    else if (valid && wr) q <= d;
endmodule

module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  bit clk, rst_n, valid, wr, fault;
  logic [7:0] d, q;
  string actor, scenario;
  int beats, errors, reads;
  bit [7:0] last_read;
  cell8 dut(clk, rst_n, valid, wr, d, q);
  always #5ns clk = !clk;

  class access_item extends uvm_sequence_item;
    string who;
    bit write_en;
    bit [7:0] value;
    function new(string name = "access_item");
      super.new(name);
    endfunction
  endclass

  typedef uvm_sequencer #(access_item) bus_sqr;
  class access_seq extends uvm_sequence #(access_item);
    function new(string name = "access_seq");
      super.new(name);
    endfunction
    task take(bit urgent = 0);
      $display("LCK_WAIT ns=%0d who=%s kind=%s blocked=%0d", $time, get_name(),
               urgent ? "grab" : "lock", is_blocked());
      if (urgent) grab(); else lock();
      $display("LCK_HAVE ns=%0d who=%s own=%0d", $time, get_name(), has_lock());
    endtask
    function void release_access(bit urgent = 0);
      if (!has_lock()) `uvm_fatal("SETUP", "cannot release unowned lock")
      $display("LCK_RELEASE ns=%0d who=%s", $time, get_name());
      if (urgent) ungrab(); else unlock();
    endfunction
    task send_one(bit write_en, bit [7:0] value = 0);
      access_item tx = new();
      $display("LCK_REQ ns=%0d who=%s op=%s own=%0d blocked=%0d",
               $time, get_name(), write_en ? "W" : "R", has_lock(), is_blocked());
      start_item(tx);
      tx.who = get_name();
      tx.write_en = write_en;
      tx.value = value;
      $display("LCK_GRANT ns=%0d who=%s op=%s", $time, tx.who, write_en ? "W" : "R");
      finish_item(tx);
    endtask
  endclass

  `include "lck-pair.sv"
  `include "lck-child.sv"
  `include "lck-grab.sv"

  class access_driver extends uvm_driver #(access_item);
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    task run_phase(uvm_phase phase);
      access_item tx;
      forever begin
        @(negedge clk);
        seq_item_port.try_next_item(tx);
        if (tx == null) begin
          $display("LCK_IDLE ns=%0d", $time);
        end else begin
          actor = tx.who;
          wr = tx.write_en;
          d = tx.value;
          valid = 1;
          @(posedge clk);
          #2ns;
          valid = 0;
          seq_item_port.item_done();
        end
      end
    endtask
  endclass

  // The monitor samples pins independently of grant, completion and sequence state.
  always @(posedge clk) if (rst_n && valid) begin
    logic [7:0] payload, old_q;
    bit bad;
    int target_ns;
    if ($isunknown({q,d})) $fatal(1, "UNKNOWN_DATA");
    beats++;
    payload = wr ? d : q;
    old_q = q;
    $display("LCK_PIN ns=%0d who=%s op=%s data=%02h old=%02h",
             $time, actor, wr ? "W" : "R", payload, old_q);
    if (!wr) begin
      reads++;
      last_read = payload;
    end
    target_ns = $time;
    #1ns;
    bad = (q !== (wr ? payload : old_q)) ||
          (!wr && (payload != 8'ha5 || target_ns > 25));
    if (bad) errors++;
    $display("LCK_CHECK ns=%0d q=%02h bad=%0d", $time, q, bad);
  end

  class lock_test extends uvm_test;
    `uvm_component_utils(lock_test)
    bus_sqr sqr;
    access_driver drv;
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
      pair_seq a = new("A");
      pair_seq b = new("B");
      parent_seq p = new("A");
      queue_seq writer = new("A");
      queue_seq maintenance = new("B");
      queue_seq urgent = new("C");
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("SETUP", "missing case")
      fault = $test$plusargs("FAULT");
      @(posedge clk);
      #1ns;
      rst_n = 1;
      if (q !== 0) `uvm_fatal("SETUP", "bad reset")
      $display("LCK_BEGIN ns=%0d case=%s fault=%0d q=%02h", $time, scenario, fault, q);
      case (scenario)
        "lck-pair": fork
          a.start(sqr);
          begin #2ns; b.start(sqr); end
        join
        "lck-child": p.start(sqr);
        "lck-grab": fork
          writer.start(sqr);
          begin #1ns; maintenance.start(sqr); end
          begin #2ns; urgent.start(sqr); end
        join
        default: `uvm_fatal("SETUP", "unknown case")
      endcase
      if (valid || sqr.is_grabbed()) `uvm_fatal("SETUP", "not drained")
      phase.drop_objection(this);
    endtask

    function void check_phase(uvm_phase phase);
      int plan = scenario == "lck-child" ? 2 : 3;
      $display("RESULT beats=%0d reads=%0d data=%02h errors=%0d end_ns=%0d",
               beats, reads, last_read, errors, $time);
      if (beats != plan || reads != 1 || errors)
        `uvm_error("LOCK_CHECK", $sformatf("read contract failed for %s", scenario))
    endfunction
  endclass
  initial run_test("lock_test");
  initial #80ns $fatal(1, "WATCHDOG sequencer lock");
endmodule
