`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class pair_reg extends uvm_reg;
    uvm_reg_field hi, lo;
    function new();
      super.new("pair_reg", 8, UVM_NO_COVERAGE);
    endfunction

    function void build();
      lo = uvm_reg_field::type_id::create("lo");
      hi = uvm_reg_field::type_id::create("hi");
      // The nominal reset argument of 7 is ignored when has_reset is zero.
      lo.configure(this, 4, 0, "RW", 0, 4'h3, 1, 0, 0);
      hi.configure(this, 4, 4, "RW", 0, 4'h7, $test$plusargs("FAULT"), 0, 0);
    endfunction
  endclass

  class mini_block extends uvm_reg_block;
    pair_reg ctrl;
    function new();
      super.new("model", UVM_NO_COVERAGE);
      ctrl = new();
      ctrl.configure(this);
      ctrl.build();
      default_map = create_map("map0", 0, 1, UVM_LITTLE_ENDIAN);
      default_map.add_reg(ctrl, 0, "RW");
      lock_model();
    endfunction
  endclass

  class fields_test extends uvm_test;
    `uvm_component_utils(fields_test)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    task run_phase(uvm_phase phase);
      mini_block model;
      pair_reg r;
      phase.raise_objection(this);
      model = new();
      r = model.ctrl;
      if (!r.predict('ha5)) `uvm_fatal("SETUP", "predict failed")
      r.set('hb6);
      $display("BEFORE desired=%0h mirrored=%0h", r.get(), r.get_mirrored_value());
      if (r.get() != 'hb6 || r.get_mirrored_value() != 'ha5)
        `uvm_fatal("SETUP", "expected desired b6 and mirror a5")

      r.reset(); // Only fields with a HARD reset entry change.
      $display("HAS register=%0b hi=%0b lo=%0b", r.has_reset(), r.hi.has_reset(), r.lo.has_reset());
      $display("RESULT desired=%0h mirrored=%0h hi_get_reset=%0h needs_update=%0b",
               r.get(), r.get_mirrored_value(), r.hi.get_reset(), r.needs_update());
      if (r.get() != 'hb3 || r.get_mirrored_value() != 'ha3 ||
          r.hi.has_reset() || r.hi.get_reset() != 'hb || !r.needs_update())
        `uvm_error("RESET_FIELD", "the upper field should preserve desired b and mirror a")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("fields_test");
endmodule
