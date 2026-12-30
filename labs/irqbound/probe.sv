// XSim UVM 1.2. All times below are integer picoseconds.
module probe;
  timeunit 1ps;
  timeprecision 1ps;
  import uvm_pkg::*;
  import irq_pkg::*;
  `include "uvm_macros.svh"
  irq_if pins();

  class irq_probe extends uvm_test;
    `uvm_component_utils(irq_probe)
    irq_monitor mon;
    uvm_tlm_analysis_fifo #(irq_item) observed;
    int rows, errors, first_error;

    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction
    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      mon = irq_monitor::type_id::create("mon",this);
      observed = new("observed",this);
    endfunction
    function void connect_phase(uvm_phase phase);
      mon.irq_ap.connect(observed.analysis_export);
    endfunction

    function void exercise(string tag, time pred_ps, time actual_ps,
                           bit [1:0] pred_flags = 2'b10, bit [1:0] actual_flags = 2'b10,
                           bit tighten_pred = 0);
      irq_item pred = new("pred");
      irq_item actual = new("actual");
      uvm_comparer fc = new(), fd = new(), rc = new(), rd = new();
      bit pass_fc, pass_fd, pass_rc, pass_rd, want_fwd, want_rev, bad;
      time delta;
      pred.time_val = pred_ps;
      actual.time_val = actual_ps;
      {pred.asserted,pred.deaserted} = pred_flags;
      {actual.asserted,actual.deaserted} = actual_flags;
      if (tighten_pred) pred.timestamp_tolerance = 1us;
      fc.verbosity = UVM_HIGH;
      rc.verbosity = UVM_HIGH;
      pass_fc = pred.compare(actual,fc);
      pass_fd = pred.do_compare(actual,fd);
      pass_rc = actual.compare(pred,rc);
      pass_rd = actual.do_compare(pred,rd);
      delta = actual_ps >= pred_ps ? actual_ps-pred_ps : pred_ps-actual_ps;
      want_fwd = (pred_flags == actual_flags) && (delta <= (tighten_pred ? 1_000_000 : 2_000_000));
      want_rev = (pred_flags == actual_flags) && (delta <= 2_000_000);
      bad = pass_fc!=want_fwd || pass_fd!=want_fwd || pass_rc!=want_rev || pass_rd!=want_rev;
      rows++;
      if (bad) begin
        errors++;
        if (!first_error) first_error=rows;
      end
      $display("IRQ_INPUT id=%0d tag=%s pred_ps=%0d actual_ps=%0d pred_flags=%02b actual_flags=%02b pred_tol=%0d actual_tol=%0d delta=%0d",
               rows,tag,pred_ps,actual_ps,pred_flags,actual_flags,pred.timestamp_tolerance,actual.timestamp_tolerance,delta);
      $display("IRQ_RESULT id=%0d f_compare=%0d f_direct=%0d f_count=%0d r_compare=%0d r_direct=%0d r_count=%0d want_f=%0d want_r=%0d bad=%0d",
               rows,pass_fc,pass_fd,fc.result,pass_rc,pass_rd,rc.result,want_fwd,want_rev,bad);
    endfunction

    task run_phase(uvm_phase phase);
      irq_item hi, lo;
      phase.raise_objection(this);
      #31ps;
      pins.interrupt=1;
      #1ps;
      pins.interrupt=0;
      #1ps;
      if (!observed.try_get(hi) || hi==null) `uvm_fatal("MONITOR","missing rise")
      if (!observed.try_get(lo) || lo==null) `uvm_fatal("MONITOR","missing fall")
      $display("IRQ_UNITS tolerance=%0d rise=%0d fall=%0d high_flags=%02b low_flags=%02b",
               hi.timestamp_tolerance,hi.time_val,lo.time_val,{hi.asserted,hi.deaserted},{lo.asserted,lo.deaserted});
      if (hi.timestamp_tolerance!=2_000_000 || lo.timestamp_tolerance!=2_000_000 ||
          hi.time_val!=31 || lo.time_val!=32 || {hi.asserted,hi.deaserted}!=2'b10 ||
          {lo.asserted,lo.deaserted}!=2'b01 || observed.used()!=0)
        `uvm_fatal("MONITOR","incorrect time units or flags")
      // Supply integer ps. Verify the delivered inputs separately in audit.py.
      exercise("same",10_000_000,10_000_000);
      exercise("late_in",10_000_000,11_999_999);
      exercise("late_edge",10_000_000,12_000_000);
      exercise("late_out",10_000_000,12_000_001);
      exercise("early_in",10_000_000,8_000_001);
      exercise("early_edge",10_000_000,8_000_000);
      exercise("early_out",10_000_000,7_999_999);
      exercise("asserted_only",10_000_000,10_000_000,2'b10,2'b00);
      exercise("deaserted_only",10_000_000,10_000_000,2'b10,2'b11);
      exercise("opposite",10_000_000,10_000_000,2'b10,2'b01);
      exercise("unequal_tol",10_000_000,11_500_000,2'b10,2'b10,1);
      // Replay the recorded timestamps of basic_test in the archived SPI project.
      exercise("basic_rise",156751000,156785000);
      exercise("basic_fall",181785000,179805000,2'b01,2'b01);
      phase.drop_objection(this);
    endtask

    function void check_phase(uvm_phase phase);
      $display("IRQ_TOTAL rows=%0d mismatches=%0d first=%0d end_ps=%0d",rows,errors,first_error,$time);
      if (errors) `uvm_error("IRQ_BOUND","comparison violates inclusive time window")
    endfunction
  endclass

  initial begin
    pins.interrupt=0;
    uvm_config_db#(virtual irq_if)::set(null,"uvm_test_top.mon","irq_vif",pins);
    run_test("irq_probe");
  end
  initial #100ps $fatal(1,"WATCHDOG");
endmodule
