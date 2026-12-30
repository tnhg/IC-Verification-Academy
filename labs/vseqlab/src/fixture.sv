`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  import fifo_pkg::*;
  `include "uvm_macros.svh"

  logic wclk=0, rclk=0;
  always #5ns wclk = ~wclk;
  always #8ns rclk = ~rclk;
  fifo_if #(DSIZE) vif(wclk,rclk);
  async_fifo #(.DSIZE(DSIZE), .ASIZE(ASIZE)) dut (
    .wclk(wclk), .wrst_n(vif.wrst_n), .winc(vif.winc), .wdata(vif.wdata), .wfull(vif.wfull),
    .rclk(rclk), .rrst_n(vif.rrst_n), .rinc(vif.rinc), .rdata(vif.rdata), .rempty(vif.rempty)
  );
  initial begin
    vif.wrst_n=0; vif.rrst_n=0;
    #22ns;
    vif.wrst_n=1; vif.rrst_n=1;
  end
  int nw,nr,ignored;
  bit visible;
  always @(vif.rmon_cb) if (vif.rrst_n && !visible && vif.rmon_cb.rempty===0) begin
    visible=1;
    $display("VSQ_VISIBLE ns=%0d empty=0",$time);
  end
  always @(posedge wclk) if (vif.wrst_n && vif.winc) begin
    if (vif.wfull!==0 || vif.wdata!==8'ha1) $fatal(1,"INVALID_WRITE");
    nw++;
    $display("VSQ_WRITE ns=%0d data=%02h full=%0d",$time,vif.wdata,vif.wfull);
  end
  always @(posedge rclk) if (vif.rrst_n && vif.rinc) begin
    if ($isunknown(vif.rempty)) $fatal(1,"UNKNOWN_EMPTY");
    if (vif.rempty) begin
      ignored++;
      $display("VSQ_READ ns=%0d empty=1 accepted=0 data=--",$time);
    end else begin
      if (vif.rdata!==8'ha1) $fatal(1,"INVALID_READ");
      nr++;
      $display("VSQ_READ ns=%0d empty=0 accepted=1 data=%02h",$time,vif.rdata);
    end
  end

  class write_one extends uvm_sequence #(wr_item);
    function new(string name="writer"); super.new(name); endfunction
    task body();
      req=new();
      start_item(req);
      req.delay=0; req.data=8'ha1;
      finish_item(req);
      $display("VSQ_DONE ns=%0d child=writer",$time);
    endtask
  endclass

  class read_one extends uvm_sequence #(rd_item);
    virtual fifo_if bus;
    bit check_empty = 1;
    bit park;
    function new(string name="reader"); super.new(name); endfunction
    task body();
      $display("VSQ_CHILD ns=%0d child=%s wait_ready=%0d parked=%0d",$time,get_name(),check_empty,park);
      if (park) #400ns; // before start_item: no grant or transfer pending
      if (check_empty) begin
        do @(bus.rmon_cb); while (bus.rmon_cb.rempty!==0);
        #1ns; // issue after the sampled read edge
      end
      $display("VSQ_ISSUE ns=%0d child=%s empty=%0d",$time,get_name(),bus.rempty);
      req=new();
      start_item(req);
      req.delay=0;
      finish_item(req);
      $display("VSQ_DONE ns=%0d child=%s",$time,get_name());
    endtask
    function void do_kill();
      $display("VSQ_KILL ns=%0d child=%s",$time,get_name());
    endfunction
  endclass

  // No virtual sequencer component is needed. The test supplies both handles.
  class coordinator extends uvm_sequence #(uvm_sequence_item);
    wr_sequencer writes;
    rd_sequencer reads;
    write_one w;
    read_one r;
    bit fault, bad;
    function new(string name="coordinator");
      super.new(name);
      w=new(); r=new();
    endfunction
    function void decide(bit want, bit got);
      bad = (want!=got);
      $display("VSQ_RULE ns=%0d w_finished=%0d r_finished=%0d r_stopped=%0d want=%0d got=%0d bad=%0d",
               $time,w.get_sequence_state()==UVM_FINISHED,r.get_sequence_state()==UVM_FINISHED,
               r.get_sequence_state()==UVM_STOPPED,want,got,bad);
    endfunction
    task recover();
      read_one retry = new("recovery");
      retry.bus=r.bus;
      $display("VSQ_RECOVER ns=%0d",$time);
      retry.start(reads,this);
    endtask
  endclass
  `include "vsq-ready.sv"
  `include "vsq-join.sv"
  `include "vsq-stop.sv"

  class virtual_test extends uvm_test;
    `uvm_component_utils(virtual_test)
    fifo_env env;
    string key;
    coordinator plan;
    function new(string name,uvm_component parent); super.new(name,parent); endfunction
    function void build_phase(uvm_phase phase);
      ready_plan a;
      join_plan b;
      stop_plan c;
      super.build_phase(phase);
      env=fifo_env::type_id::create("env",this);
      if (!$value$plusargs("CASE=%s",key)) `uvm_fatal("SETUP","missing case")
      case(key)
        "vsq-ready": begin a=new(); plan=a; end
        "vsq-join": begin b=new(); plan=b; end
        "vsq-stop": begin c=new(); plan=c; end
        default: `uvm_fatal("SETUP","unknown case")
      endcase
      plan.fault=$test$plusargs("FAULT");
    endfunction
    task run_phase(uvm_phase phase);
      phase.raise_objection(this);
      #31ns;
      plan.writes=env.wagt.sqr;
      plan.reads=env.ragt.sqr;
      plan.r.bus=vif;
      $display("VSQ_BEGIN ns=%0d case=%s fault=%0d",$time,key,plan.fault);
      plan.start(null);
      $display("VSQ_RETURN ns=%0d parent_finished=%0d",$time,plan.get_sequence_state()==UVM_FINISHED);
      if ($time >= 250ns) `uvm_fatal("SETUP","late completion")
      #(250ns-$time);
      phase.drop_objection(this);
    endtask
    function void check_phase(uvm_phase phase);
      $display("RESULT write=%0d read=%0d ignored=%0d matched=%0d pending=%0d bad=%0d end_ns=%0d",
               nw,nr,ignored,env.sb.n_match,env.sb.pending(),plan.bad,$time);
      if (!visible || nw!=1 || nr!=1 || env.wagt.mon.n_accepted!=nw || env.ragt.mon.n_accepted!=nr ||
          env.ragt.mon.n_ignored!=ignored || env.sb.n_match!=1 || env.sb.pending()!=0)
        `uvm_fatal("FLOW","unexpected RTL or verification flow")
      if (plan.bad) `uvm_error("VSQ_CHECK",$sformatf("incorrect coordination for %s",key))
    endfunction
  endclass
  initial begin
    uvm_config_db#(virtual fifo_if)::set(null,"uvm_test_top.*","vif",vif);
    run_test("virtual_test");
  end
  initial #350ns $fatal(1,"WATCHDOG");
endmodule
