`timescale 1ns/1ps
// A small synchronous register with a selectable one-bit reset fault.
module ctrl_dut(
  input logic clk, rst_n, wr_en, fault,
  input logic [7:0] wr_data,
  output logic [7:0] q
);
  always_ff @(posedge clk) begin
    if (!rst_n) q <= fault ? 8'h3d : 8'h3c;
    else if (wr_en) q <= wr_data;
  end
endmodule

module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  bit clk, wr_en, fault;
  bit rst_n = 1;
  logic [7:0] q;
  always #5 clk = ~clk;
  ctrl_dut dut(.clk(clk), .rst_n(rst_n), .wr_en(wr_en), .fault(fault),
               .wr_data(8'ha5), .q(q));

  class ctrl_reg extends uvm_reg;
    uvm_reg_field data;
    int unsigned reads;
    function new();
      super.new("ctrl", 8, UVM_NO_COVERAGE);
    endfunction
    function void build();
      data = uvm_reg_field::type_id::create("data");
      data.configure(this, 8, 0, "RW", 0, 8'h3c, 1, 0, 0);
    endfunction

    // Read the DUT signal directly, without a DPI lookup.
    virtual task backdoor_read(uvm_reg_item rw);
      if ($isunknown(q)) `uvm_fatal("SETUP", "DUT value contains X or Z")
      rw.value[0] = q;
      rw.status = UVM_IS_OK;
      reads++;
      $display("BACKDOOR reads=%0d q=%02h", reads, q);
    endtask
  endclass

  class mini_block extends uvm_reg_block;
    ctrl_reg ctrl;
    function new();
      super.new("model", UVM_NO_COVERAGE);
      ctrl = new();
      ctrl.configure(this, null, "experiment.dut.q");
      ctrl.build();
      default_map = create_map("map0", 0, 1, UVM_LITTLE_ENDIAN);
      default_map.add_reg(ctrl, 0, "RW");
      lock_model();
    endfunction
  endclass

  class check_test extends uvm_test;
    `uvm_component_utils(check_test)
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    task run_phase(uvm_phase phase);
      mini_block model;
      uvm_status_e status;
      bit [7:0] model_only, pin_before;
      phase.raise_objection(this);
      model = new();
      fault = $test$plusargs("FAULT");

      // Change inputs on falling edges, observe the result after the rising edge.
      @(negedge clk);
      wr_en = 1;
      @(negedge clk);
      wr_en = 0;
      if (q !== 8'ha5) `uvm_fatal("SETUP", "hardware write failed")
      if (!model.ctrl.predict(q)) `uvm_fatal("SETUP", "predict failed")
      $display("WRITTEN mirror=%0h q=%02h", model.ctrl.get_mirrored_value(), q);

      model.reset();
      model_only = model.ctrl.get_mirrored_value();
      pin_before = q;
      $display("MODEL_ONLY mirror=%02h q=%02h", model_only, pin_before);
      if (model_only != 'h3c || q !== 8'ha5)
        `uvm_fatal("SETUP", "model reset must leave the DUT alone")

      rst_n = 0;
      @(negedge clk);
      rst_n = 1;
      $display("PIN_RESET expected=%0h q=%02h", model.ctrl.get_mirrored_value(), q);
      model.ctrl.mirror(status, UVM_CHECK, UVM_BACKDOOR);
      if (status != UVM_IS_OK || model.ctrl.reads != 1)
        `uvm_fatal("SETUP", "expected one successful backdoor read")
      $display("RESULT model_only=%02h/%02h after_pin=%02h status=%s final_mirror=%0h",
               model_only, pin_before, q, status.name(), model.ctrl.get_mirrored_value());
      phase.drop_objection(this);
    endtask
  endclass
  initial run_test("check_test");
endmodule
