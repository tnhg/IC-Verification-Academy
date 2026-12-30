`timescale 1ns/1ps
// Two static interfaces. The receiver sees only pins at each rising edge.
interface lane_if(input logic clk);
  int lane;
  bit valid;
  logic [7:0] data;
  int hits;
  bit [7:0] last;
  always @(posedge clk) begin
    if (valid) begin
      if ($isunknown(data)) $fatal(1, "UNKNOWN_DATA");
      hits++;
      last = data;
      $display("CFG_PIN ns=%0d lane=%0d data=%02h hits=%0d", $time, lane, data, hits);
    end
  end
endinterface

module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  bit clk;
  always #5ns clk = ~clk;
  lane_if link0(clk);
  lane_if link1(clk);
  typedef virtual lane_if lane_vif;
  typedef uvm_config_db#(lane_vif) lane_db;

  class profile extends uvm_object;
    bit [7:0] token;
    function new(bit [7:0] value);
      super.new("profile");
      token = value;
    endfunction
  endclass
  typedef uvm_config_db#(profile) profile_db;

  class lane_driver extends uvm_component;
    lane_vif vif;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function bit read_lane();
      bit found = lane_db::get(this, "", "vif", vif);
      if (vif == null)
        `uvm_fatal("NULL_VIF", "no valid handle for this experiment")
      $display("CFG_GET ns=%0d who=%s key=vif kind=lane ok=%0d cached=%0d",
               $time, get_full_name(), found, vif.lane);
      return found;
    endfunction

    task send(bit [7:0] value);
      $display("CFG_DRIVE ns=%0d who=%s lane=%0d data=%02h",
               $time, get_full_name(), vif.lane, value);
      vif.data = value;
      vif.valid = 1;
      @(negedge vif.clk);
      vif.valid = 0;
    endtask
  endclass

  class bench_test extends uvm_test;
    lane_driver drv0, drv1;
    lane_vif p0, p1;
    bit fault;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      fault = $test$plusargs("FAULT");
      $display("CFG_BEGIN ns=%0d fault=%0d", $time, fault);
      if (!lane_db::get(this, "", "physical0", p0) ||
          !lane_db::get(this, "", "physical1", p1))
        `uvm_fatal("BOOT", "fixture must connect both lanes")
      if (p0.lane != 0 || p1.lane != 1)
        `uvm_fatal("BOOT", "wrong lane identity")
      drv0 = new("drv0", this);
      drv1 = new("drv1", this);
    endfunction

    function void put_lane(string target, lane_vif port);
      $display("CFG_SET ns=%0d who=%s target=%s key=vif kind=lane value=%0d",
               $time, get_full_name(), target, port.lane);
      lane_db::set(this, target, "vif", port);
    endfunction

    function void check_pins(int n0, int n1, bit [7:0] d0, bit [7:0] d1);
      $display("RESULT hits0=%0d hits1=%0d last0=%02h last1=%02h",
               p0.hits, p1.hits, p0.last, p1.last);
      if (p0.hits != n0 || p1.hits != n1 || p0.last !== d0 || p1.last !== d1)
        `uvm_error("CFG_CHECK", $sformatf("expected hits0=%0d hits1=%0d last0=%02h last1=%02h",
                                       n0, n1, d0, d1))
    endfunction
  endclass

  `include "cfg-route.sv"
  `include "cfg-type.sv"
  `include "cfg-handle.sv"
  `include "cfg-refresh.sv"

  initial begin
    link0.lane = 0;
    link1.lane = 1;
    lane_db::set(null, "uvm_test_top", "physical0", link0);
    lane_db::set(null, "uvm_test_top", "physical1", link1);
    run_test();
  end

  initial #100ns $fatal(1, "WATCHDOG incomplete experiment");
endmodule
