`timescale 1ns/1ps
`include "simple_dual_port_ram.sv"

interface ram_if(input bit clk);
  bit valid, we;                    // valid marks a testbench sample only
  bit [2:0] wa, ra;
  bit [7:0] wd;
  logic [7:0] rd;                   // preserve X on uninitialized reads
endinterface

package ram_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  string mode;

  class ram_item extends uvm_sequence_item;
    `uvm_object_utils(ram_item)
    bit we;
    bit [2:0] wa, ra;
    bit [7:0] wd;
    logic [7:0] rd;
    function new(string name="ram_item");
      super.new(name);
    endfunction
  endclass

  class ram_seq extends uvm_sequence #(ram_item);
    `uvm_object_utils(ram_seq)
    function new(string name="ram_seq");
      super.new(name);
    endfunction
    task send(bit we, bit [2:0] wa, bit [7:0] wd, bit [2:0] ra);
      ram_item t = ram_item::type_id::create("req");
      start_item(t);
      t.we = we; t.wa = wa; t.wd = wd; t.ra = ra;
      finish_item(t);
    endtask
    task body();
      //   we wa data    ra
      send(1, 1, 8'h3c, 1);
      send(1, 6, 8'ha5, 1);
      send(1, 1, 8'hc3, 1);
      send(0, 0, 8'h00, 6);
    endtask
  endclass

  class ram_driver extends uvm_driver #(ram_item);
    `uvm_component_utils(ram_driver)
    virtual ram_if vif;
    int sent;
    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction
    task run_phase(uvm_phase phase);
      forever begin
        seq_item_port.get_next_item(req);
        @(negedge vif.clk);
        vif.valid = 1; vif.we = req.we; vif.wa = req.wa;
        vif.wd = req.wd; vif.ra = req.ra;
        sent++;
        $display("LAB_DRIVE ns=%0d n=%0d we=%b wa=%0d wd=%02h ra=%0d",
                 $time,sent,req.we,req.wa,req.wd,req.ra);
        seq_item_port.item_done();   // pins driven, monitor may still be busy
        @(posedge vif.clk);
        #3ns; vif.valid = 0; vif.we = 0;
      end
    endtask
  endclass

  class ram_monitor extends uvm_monitor;
    `uvm_component_utils(ram_monitor)
    virtual ram_if vif;
    uvm_analysis_port #(ram_item) ap;
    uvm_event published;
    int samples;
    function new(string name, uvm_component parent);
      super.new(name,parent);
      ap = new("ap",this);
      published = new("published");
    endfunction
    task run_phase(uvm_phase phase);
      ram_item t;
      forever begin
        @(posedge vif.clk);
        if (!vif.valid) continue;
        t = ram_item::type_id::create("observed");
        t.we = vif.we; t.wa = vif.wa; t.wd = vif.wd; t.ra = vif.ra;
        if (mode == "early") t.rd = vif.rd;  // before the NBA write
        #2ns;
        if (mode != "early") t.rd = vif.rd;
        samples++;
        $display("LAB_MON ns=%0d n=%0d ra=%0d rd=%02h",$time,samples,t.ra,t.rd);
        ap.write(t);
        published.trigger();
      end
    endtask
  endclass

  class ram_scoreboard extends uvm_subscriber #(ram_item);
    `uvm_component_utils(ram_scoreboard)
    logic [7:0] model [8];
    int compared, errors;
    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction
    function void write(ram_item t);
      bit mismatch;
      if (t.we) model[t.wa] = t.wd; // expected read AFTER the clock edge
      mismatch = $isunknown(t.rd) || (t.rd !== model[t.ra]);
      compared++;
      errors += mismatch;
      $display("LAB_COMPARE ns=%0d n=%0d want=%02h got=%02h bad=%0d",
               $time,compared,model[t.ra],t.rd,mismatch);
    endfunction
  endclass

  class ram_env extends uvm_env;
    `uvm_component_utils(ram_env)
    uvm_sequencer #(ram_item) seqr;
    ram_driver drv;
    ram_monitor mon;
    ram_scoreboard sb;
    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction
    function void build_phase(uvm_phase phase);
      virtual ram_if vif;
      super.build_phase(phase);
      if (!uvm_config_db#(virtual ram_if)::get(this,"","vif",vif))
        `uvm_fatal("VIF","missing RAM interface")
      seqr = uvm_sequencer#(ram_item)::type_id::create("seqr",this);
      drv = ram_driver::type_id::create("drv",this);
      mon = ram_monitor::type_id::create("mon",this);
      sb = ram_scoreboard::type_id::create("sb",this);
      drv.vif = vif; mon.vif = vif;
      $display("LAB_BUILD ns=%0d path=%s children=%0d",$time,get_full_name(),get_num_children());
    endfunction
    function void connect_phase(uvm_phase phase);
      drv.seq_item_port.connect(seqr.seq_item_export);
      if (mode != "unwired") mon.ap.connect(sb.analysis_export);
    endfunction
    function void start_of_simulation_phase(uvm_phase phase);
      $display("LAB_LINK ns=%0d driver=%0d monitor=%0d",
               $time,drv.seq_item_port.size(),mon.ap.size());
    endfunction
  endclass

  class ram_test extends uvm_test;
    `uvm_component_utils(ram_test)
    ram_env env;
    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction
    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      env = ram_env::type_id::create("env",this);
    endfunction
    task run_phase(uvm_phase phase);
      ram_seq seq;
      phase.raise_objection(this);
      $display("LAB_RAISE ns=%0d",$time);
      seq = ram_seq::type_id::create("seq");
      seq.start(env.seqr);
      $display("LAB_SEQ_END ns=%0d sent=%0d samples=%0d",$time,env.drv.sent,env.mon.samples);
      if (mode != "drop") env.mon.published.wait_trigger();
      $display("LAB_DROP ns=%0d samples=%0d",$time,env.mon.samples);
      phase.drop_objection(this);
    endtask
    function void check_phase(uvm_phase phase);
      $display("RESULT case=%s sent=%0d samples=%0d compared=%0d errors=%0d end_ns=%0d",
               mode,env.drv.sent,env.mon.samples,env.sb.compared,env.sb.errors,$time);
      if (env.drv.sent != 4 || env.mon.samples != 4)
        `uvm_error("MISSING_SAMPLE","incomplete observation")
      else if (env.mon.ap.size() != 1 || env.sb.compared != 4)
        `uvm_error("MISSING_LINK","missing scoreboard traffic")
      else if (env.sb.errors != 0)
        `uvm_error("READ_MISMATCH","observed data differs")
    endfunction
  endclass
endpackage

module top;
  import uvm_pkg::*;
  import ram_pkg::*;
  bit clk;
  ram_if bus(clk);
  simple_dual_port_ram dut(clk,bus.we,bus.wa,bus.wd,bus.ra,bus.rd);
  always #5ns clk = !clk;
  initial begin
    if (!$value$plusargs("CASE=%s",mode)) mode = "normal";
    if (!(mode inside {"normal","unwired","early","drop"})) $fatal(1,"bad CASE");
    uvm_config_db#(virtual ram_if)::set(null,"uvm_test_top.env","vif",bus);
    $display("LAB_START ns=%0d mode=%s",$time,mode);
    run_test("ram_test");
  end
  // Independent pin evidence, visible even when the analysis path is disconnected.
  always @(posedge clk) if (bus.valid) begin
    #1ns;
    $display("LAB_PIN ns=%0d ra=%0d rd=%02h",$time,bus.ra,bus.rd);
  end
  initial #100ns $fatal(1,"WATCHDOG");
endmodule
