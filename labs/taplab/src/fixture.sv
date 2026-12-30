`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  `uvm_analysis_imp_decl(_axis)
  `uvm_analysis_imp_decl(_link)
  typedef bit [31:0] word_t;
  typedef bit [39:0] beat_t; // {classroom reset generation, payload}
  bit clk;
  always #5ns clk = !clk;

  class tap_test extends uvm_test;
    `uvm_component_utils(tap_test)
    uvm_analysis_port #(beat_t) in_ap, out_ap;
    uvm_tlm_analysis_fifo #(beat_t) in_fifo, out_fifo;
    uvm_analysis_imp_axis #(beat_t,tap_test) side_in;
    uvm_analysis_imp_link #(beat_t,tap_test) side_out;
    string scenario;
    bit fault, rst, push, pop;
    bit [7:0] epoch;
    word_t din, dout;
    int tick, in_seen, out_seen;
    word_t raw_q[$], callback_q[$];
    int accepted, paired, extra, cancelled, raw_bad;
    int cb_pairs, cb_extra, cb_bad;
    bit held, route_bad, order_bad, reset_bad;
    beat_t saved;
    int fifo_pairs, fifo_bad, cross_epoch;

    function new(string name, uvm_component parent);
      super.new(name,parent);
      in_ap = new("in_ap",this);
      out_ap = new("out_ap",this);
      side_in = new("side_in",this);
      side_out = new("side_out",this);
      in_fifo = new("in_fifo",this);
      out_fifo = new("out_fifo",this);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      if (!$value$plusargs("CASE=%s",scenario)) `uvm_fatal("SETUP","no case")
      fault = $test$plusargs("FAULT");
    endfunction
    `include "tap-route.sv"
    `include "tap-order.sv"
    `include "tap-reset.sv"

    // A classroom timing oracle samples both sides as one unit. A new input
    // cannot explain an output when there was no prior outstanding beat.
    function void sample_raw();
      word_t expected;
      if (rst) begin
        cancelled += raw_q.size();
        raw_q.delete();
      end else begin
        if (pop) begin
          if (!raw_q.size()) extra++;
          else begin
            expected = raw_q.pop_front();
            paired++;
            if (expected != dout) raw_bad++;
          end
        end
        if (push) begin
          accepted++;
          raw_q.push_back(din);
        end
      end
    endfunction

    task cycle(bit reset_now, bit put_now, word_t input_word, bit send_now, word_t output_word);
      string order;
      int held_epoch;
      rst = reset_now; push = put_now; pop = send_now;
      din = input_word; dout = output_word;
      @(posedge clk);
      tick++;
      if (rst) epoch++;
      if (rst) order = "RST";
      else if (scenario == "tap-order" && !fault) order = "OI";
      else order = "IO";
      $display("TAP_PIN ns=%0d tick=%0d epoch=%0d rst=%0d push=%0d din=%08h pop=%0d dout=%08h order=%s",
               $time,tick,epoch,rst,push,din,pop,dout,order);
      sample_raw();
      if (!rst) publish();
      if (scenario == "tap-reset") read_ahead();
      $display("TAP_RAW ns=%0d tick=%0d accepted=%0d paired=%0d extra=%0d cancel=%0d pending=%0d bad=%0d",
               $time,tick,accepted,paired,extra,cancelled,raw_q.size(),raw_bad);
      $display("TAP_FIFO ns=%0d tick=%0d in_seen=%0d out_seen=%0d in_fifo=%0d out_fifo=%0d",
               $time,tick,in_seen,out_seen,in_fifo.used(),out_fifo.used());
      if (scenario == "tap-order")
        $display("TAP_ORDER ns=%0d tick=%0d paired=%0d extra=%0d pending=%0d bad=%0d",
                 $time,tick,cb_pairs,cb_extra,callback_q.size(),cb_bad);
      if (scenario == "tap-reset") begin
        held_epoch = -1;
        if (held) held_epoch = int'(saved[39:32]);
        $display("TAP_RESET ns=%0d tick=%0d held=%0d held_epoch=%0d paired=%0d bad=%0d cross=%0d",
                 $time,tick,held,held_epoch,fifo_pairs,fifo_bad,cross_epoch);
      end
      #1ns;
    endtask

    task run_phase(uvm_phase phase);
      phase.raise_objection(this);
      $display("TAP_BEGIN ns=%0d case=%s fault=%0d in_links=%0d out_links=%0d",
               $time,scenario,fault,in_ap.size(),out_ap.size());
      case (scenario)
        "tap-route","tap-order": begin
          cycle(0,1,32'ha0000000,0,0);
          cycle(0,1,32'ha0000001,1,32'ha0000000);
          cycle(0,0,0,1,32'ha0000001);
          if (scenario == "tap-order")
            cycle(0,1,32'hb0000001,1,32'hb0000001); // illegal bypass on an empty queue
        end
        "tap-reset": begin
          cycle(0,1,32'ha0000000,0,0);
          cycle(0,1,32'ha0000001,0,0);
          cycle(1,0,0,0,0);
          cycle(0,1,32'ha0000000,0,0); // payload deliberately reused
          cycle(0,0,0,1,32'ha0000000);
        end
        default: `uvm_fatal("SETUP","unknown case")
      endcase
      phase.drop_objection(this);
    endtask

    function void check_phase(uvm_phase phase);
      if (raw_bad || accepted != paired + cancelled + raw_q.size() ||
          in_seen != accepted || out_seen != paired + extra)
        `uvm_fatal("SETUP","invalid reference or missing side callback")
      if (scenario == "tap-route") route_bad = route_lost();
      if (scenario == "tap-order")
        order_bad = cb_pairs != paired || cb_extra != extra ||
                    callback_q.size() != raw_q.size() || cb_bad != raw_bad;
      if (scenario == "tap-reset")
        reset_bad = cross_epoch != 0 || fifo_bad != 0 || fifo_pairs != paired ||
                    held || in_fifo.used() != 0 || out_fifo.used() != 0;
      $display("RESULT ticks=%0d route_bad=%0d order_bad=%0d reset_bad=%0d end_ns=%0d",
               tick,route_bad,order_bad,reset_bad,$time);
      if (route_bad || order_bad || reset_bad)
        `uvm_error("TAP_CHECK", $sformatf("observation path disagrees for %s",scenario))
    endfunction
  endclass

  initial run_test("tap_test");
  initial #200ns $fatal(1,"WATCHDOG");
endmodule
