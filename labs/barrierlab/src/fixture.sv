`timescale 1ns/1ps
`include "twoflop_sync.sv"
`include "req_ack_sync.sv"

module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  bit clk_src, clk_dst, send;
  bit rst_n = 1;
  bit [7:0] data_in;
  wire busy, received;
  wire [7:0] data_out;
  req_ack_sync dut(clk_src,rst_n,send,data_in,busy,clk_dst,data_out,received);

  always #3ns clk_src = !clk_src;
  initial begin
    #4ns; clk_dst = 1;
    forever #5ns clk_dst = !clk_dst;
  end
  // Count real pin transfers independently of the UVM rendezvous.
  int sent, seen;
  always @(posedge clk_src) if (rst_n && send && !busy) sent++;
  always @(posedge clk_dst) begin
    #100ps;
    if (rst_n && received) seen++;
  end

  class bar_test extends uvm_test;
    `uvm_component_utils(bar_test)
    uvm_barrier gate;
    string scenario;
    bit fault, automatic_reset;
    event source_sample;
    int epoch, last_seen, cancelled, committed, early, stale, returns;

    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction

    `include "bar-count.sv"
    `include "bar-reset.sv"

    task drive_word(int turn, bit [7:0] data);
      @(negedge clk_src);
      #100ps;
      if (busy !== 0) `uvm_fatal("DUT","source still busy")
      data_in = data;
      send = 1;
      @(posedge clk_src);
      #1ns;
      if (busy !== 1 || sent != turn) `uvm_fatal("DUT","no source acceptance")
      $display("BAR_SRC ns=%0d round=%0d epoch=%0d data=%02h busy=%0d",
               $time,turn,epoch,data_in,busy);
      ->source_sample;
      @(negedge clk_src);
      #100ps;
      send = 0;
      data_in = 0;
    endtask

    // Only this source observer can declare the round successful. Returning
    // from wait_for alone proves neither destination identity nor reset history.
    task observe_source(int turn);
      int origin;
      bit got, commit;
      @(source_sample);
      origin = epoch;
      gate.wait_for();
      got = (last_seen == turn);
      commit = accept_return(origin);
      returns++;
      if (commit) begin
        committed++;
        if (epoch != origin) stale++;
        else if (!got) early++;
      end
      $display("BAR_RETURN ns=%0d round=%0d epoch=%0d start_epoch=%0d seen=%0d commit=%0d",
               $time,turn,epoch,origin,got,commit);
    endtask

    task transfer(int turn, bit [7:0] data, bit interrupt_now);
      fork
        drive_word(turn,data);
        observe_source(turn);
        second_observer(turn);
        begin
          if (interrupt_now) cancel_transfer(turn);
          else observe_destination(turn,data);
        end
      join
      if (!interrupt_now) begin
        @(negedge busy);
        #1ns;
        $display("BAR_IDLE ns=%0d round=%0d busy=%0d received=%0d waiters=%0d",
                 $time,turn,busy,received,gate.get_num_waiters());
      end
    endtask
    `include "bar-reuse.sv"

    task run_phase(uvm_phase phase);
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s",scenario)) `uvm_fatal("SETUP","missing case")
      if (scenario != "bar-count" && scenario != "bar-reuse" && scenario != "bar-reset")
        `uvm_fatal("SETUP","unknown case")
      fault = $test$plusargs("FAULT");
      setup_gate();
      $display("BAR_BEGIN ns=%0d case=%s fault=%0d threshold=%0d auto=%0d",
               $time,scenario,fault,gate.get_threshold(),automatic_reset);
      #0.5ns; rst_n = 0;
      #11ns; rst_n = 1;
      run_rounds();
      phase.drop_objection(this);
    endtask

    function void check_phase(uvm_phase phase);
      if (sent != seen + cancelled || sent != returns || !seen ||
          busy !== 0 || gate.get_num_waiters() != 0)
        `uvm_fatal("SETUP","incomplete pin trace or stranded observer")
      $display("RESULT sent=%0d seen=%0d cancelled=%0d committed=%0d early=%0d stale=%0d end_ns=%0d",
               sent,seen,cancelled,committed,early,stale,$time);
      if (early || stale || committed != seen)
        `uvm_error("BAR_CHECK",$sformatf("invalid rendezvous for %s",scenario))
    endfunction
  endclass

  initial run_test("bar_test");
  initial #300ns $fatal(1,"WATCHDOG");
endmodule
