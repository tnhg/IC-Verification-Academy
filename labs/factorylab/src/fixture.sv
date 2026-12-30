`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class and_tester extends uvm_component;
    `uvm_component_utils(and_tester)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    virtual function int apply_op(int a, int b);
      return a & b;
    endfunction
  endclass

  class add_tester extends and_tester;
    `uvm_component_utils(add_tester)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    virtual function int apply_op(int a, int b);
      return a + b;
    endfunction
  endclass

  class xor_tester extends and_tester;
    `uvm_component_utils(xor_tester)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    virtual function int apply_op(int a, int b);
      return a ^ b;
    endfunction
  endclass

  class mul_tester extends and_tester;
    `uvm_component_utils(mul_tester)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    virtual function int apply_op(int a, int b);
      return a * b;
    endfunction
  endclass

  class tester_bank extends uvm_env;
    `uvm_component_utils(tester_bank)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
  endclass

  class factory_test extends uvm_test;
    `uvm_component_utils(factory_test)
    tester_bank env_h;
    and_tester ctrl, left, right;
    string scenario;
    bit fault;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    function void show(and_tester h, string via = "factory");
      $display("FAC_CREATE ns=%0d via=%s path=%s actual=%s",
               $time, via, h.get_full_name(), h.get_type_name());
    endfunction

    function void by_type();
      and_tester::type_id::set_type_override(add_tester::get_type());
      $display("FAC_RULE ns=%0d kind=type target=add_tester", $time);
    endfunction

    function void by_path(uvm_object_wrapper target, string rel);
      and_tester::type_id::set_inst_override(target, rel, this);
      $display("FAC_RULE ns=%0d kind=inst parent=%s rel=%s target=%s",
               $time, get_full_name(), rel, target.get_type_name());
    endfunction

    function void create_three();
      ctrl = and_tester::type_id::create("ctrl", this);
      show(ctrl);
      left = and_tester::type_id::create("left", env_h);
      show(left);
      right = and_tester::type_id::create("right", env_h);
      show(right);
    endfunction

    `include "fac-type.sv"
    `include "fac-path.sv"
    `include "fac-order.sv"

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("CASE", "missing case")
      fault = $test$plusargs("FAULT");
      env_h = tester_bank::type_id::create("env_h", this);
      $display("FAC_BEGIN ns=%0d case=%s fault=%0d env=%s requested=and_tester",
               $time, scenario, fault, env_h.get_full_name());
      case (scenario)
        "fac-type": check_type();
        "fac-path": check_path();
        "fac-order": check_order();
        default: `uvm_fatal("CASE", "unknown case")
      endcase
    endfunction

    function int probe(and_tester h);
      int y = h.apply_op(6, 3);
      $display("FAC_CALL ns=%0d site=%s a=6 b=3 y=%0d", $time, h.get_name(), y);
      return y;
    endfunction

    task run_phase(uvm_phase phase);
      int a, b, c;
      bit good;
      phase.raise_objection(this);
      #5ns; a = probe(ctrl);
      #5ns; b = probe(left);
      #5ns; c = probe(right);
      case (scenario)
        "fac-type": good = a == 2 && b == 9 && c == 9;
        "fac-path": good = a == 9 && b == 18 && c == 9;
        "fac-order": good = a == 9 && b == 18 && c == 5;
      endcase
      $display("RESULT ctrl=%0d left=%0d right=%0d end_ns=%0d", a, b, c, $time);
      if (!good)
        `uvm_error("FAC_CHECK", $sformatf("unexpected operation for %s", scenario))
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("factory_test");
  initial #100ns $fatal(1, "WATCHDOG unfinished factory scenario");
endmodule
