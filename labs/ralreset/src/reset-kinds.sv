`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  class mode_reg extends uvm_reg;
    uvm_reg_field mode;
    function new();
      super.new("mode_reg", 8, UVM_NO_COVERAGE);
    endfunction

    function void build();
      mode = uvm_reg_field::type_id::create("mode");
      // parent, width, lsb, access, volatile, reset, has_reset, rand, individual
      mode.configure(this, 8, 0, "RW", 0, 8'h12, 1, 0, 0);
      // A named reset value is independent of the default HARD reset.
      if (!$test$plusargs("FAULT")) mode.set_reset(8'h34, "SOFT");
    endfunction
  endclass

  class mini_block extends uvm_reg_block;
    mode_reg ctrl;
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

  class kinds_test extends uvm_test;
    `uvm_component_utils(kinds_test)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    task run_phase(uvm_phase phase);
      mini_block model;
      mode_reg r;
      bit [7:0] hard_value, desired, mirrored;
      phase.raise_objection(this);
      model = new();
      r = model.ctrl;

      model.reset(); // default kind is HARD
      hard_value = r.get_mirrored_value();
      $display("HARD value=%02h has_soft=%0b", hard_value, r.mode.has_reset("SOFT"));
      if (hard_value != 'h12 || r.get() != 'h12)
        `uvm_fatal("SETUP", "HARD reset must set desired and mirrored to 12")

      // Pretend the last observed value was 9a. Plan a future write of ab.
      if (!r.predict('h9a)) `uvm_fatal("SETUP", "predict failed")
      r.set('hab);
      desired = r.get();
      mirrored = r.get_mirrored_value();
      $display("BEFORE desired=%02h mirrored=%02h soft_get_reset=%0h",
               desired, mirrored, r.mode.get_reset("SOFT"));
      if (desired != 'hab || mirrored != 'h9a)
        `uvm_fatal("SETUP", "the desired and mirrored values must differ")

      model.reset("SOFT");
      $display("RESULT hard=%02h before=%02h/%02h soft=%0h/%0h",
               hard_value, desired, mirrored, r.get(), r.get_mirrored_value());
      if (r.get() != 'h34 || r.get_mirrored_value() != 'h34)
        `uvm_error("RESET_KIND", "SOFT reset did not restore 34")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("kinds_test");
endmodule
