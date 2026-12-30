`timescale 1ns/1ps
// One 16-bit register. Every rising edge with valid=1 accepts one write.
module word_dut(input logic clk, rst_n, valid, toggle_hi,
                input logic [1:0] lanes, input logic [15:0] data,
                output logic [15:0] q);
  always_ff @(posedge clk) begin
    if (!rst_n) q <= 16'ha63c;
    else if (valid) begin
      if (lanes[0]) q[7:0] <= data[7:0];
      if (lanes[1]) q[15:8] <= toggle_hi ? q[15:8] ^ data[15:8] : data[15:8];
    end
  end
endmodule

module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  bit clk, rst_n, valid, toggle_hi;
  bit [1:0] lanes;
  bit [15:0] data;
  logic [15:0] q;
  always #5ns clk = ~clk;
  word_dut dut(.*);

  class beat extends uvm_sequence_item;
    `uvm_object_utils(beat)
    bit [1:0] strobe;
    bit [15:0] payload;
    function new(string name = "beat");
      super.new(name);
    endfunction
  endclass

  class write_adapter extends uvm_reg_adapter;
    bit force_low;
    function new();
      super.new("write_adapter");
      supports_byte_enable = 1;
    endfunction

    virtual function uvm_sequence_item reg2bus(const ref uvm_reg_bus_op rw);
      beat pkt = new();
      pkt.strobe = rw.byte_en[1:0];
      pkt.payload = rw.data[15:0];
      return pkt;
    endfunction

    virtual function void bus2reg(uvm_sequence_item bus_item, ref uvm_reg_bus_op rw);
      beat pkt;
      if (!$cast(pkt,bus_item)) `uvm_fatal("SETUP", "wrong transaction type")
      rw.kind = UVM_WRITE;
      rw.addr = 0;
      rw.data = pkt.payload;
      rw.byte_en = force_low ? 2'b01 : pkt.strobe;
      rw.status = UVM_IS_OK;
      $display("BYT_MAP ns=%0d be=%02b data=%04h", $time, rw.byte_en[1:0], rw.data[15:0]);
    endfunction
  endclass

  class word_reg extends uvm_reg;
    uvm_reg_field lo, hi;
    function new();
      super.new("word0", 16, UVM_NO_COVERAGE);
    endfunction
    function void build(bit whole, bit toggle);
      lo = new("lo");
      if (whole) lo.configure(this, 16, 0, "RW", 0, 16'ha63c, 1, 0, 0);
      else begin
        lo.configure(this, 8, 0, "RW", 0, 8'h3c, 1, 0, 0);
        hi = new("hi");
        hi.configure(this, 8, 8, toggle ? "W1T" : "RW", 0, 8'ha6, 1, 0, 0);
      end
    endfunction
  endclass

  class word_block extends uvm_reg_block;
    word_reg word0;
    function new(bit whole, bit toggle);
      super.new("model", UVM_NO_COVERAGE);
      word0 = new();
      word0.configure(this);
      word0.build(whole, toggle);
      default_map = create_map("map0", 0, 2, UVM_LITTLE_ENDIAN);
      default_map.add_reg(word0, 0, "RW");
      lock_model();
      reset();
    endfunction
  endclass

  class mirror_tap extends uvm_subscriber #(uvm_reg_item);
    word_reg target;
    int seen;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    virtual function void write(uvm_reg_item t);
      bit [15:0] mirrored;
      if (t.element != target || t.kind != UVM_WRITE || t.status != UVM_IS_OK)
        `uvm_fatal("SETUP", "invalid predictor output")
      mirrored = target.get_mirrored_value();
      seen++;
      $display("BYT_PRED ns=%0d n=%0d data=%04h mirror=%04h",
               $time, seen, t.value[0][15:0], mirrored);
    endfunction
  endclass

  class byte_test extends uvm_test;
    `uvm_component_utils(byte_test)
    uvm_analysis_port #(beat) observed;
    uvm_reg_predictor #(beat) pred;
    write_adapter adapter;
    word_block model;
    mirror_tap tap;
    bit fault, whole;
    string scenario;
    int writes, errors;

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("SETUP", "missing case")
      fault = $test$plusargs("FAULT");
      whole = fault && scenario == "byt-field";
      toggle_hi = scenario == "byt-repeat";
      observed = new("observed", this);
      pred = new("pred", this);
      adapter = new();
      model = new(whole, toggle_hi);
      tap = new("tap", this);
    endfunction

    function void connect_phase(uvm_phase phase);
      pred.map = model.default_map;
      pred.adapter = adapter;
      tap.target = model.word0;
      observed.connect(pred.bus_in);
      pred.reg_ap.connect(tap.analysis_export);
    endfunction

    task transfer(bit [1:0] mask, bit [15:0] value, bit repeat_sample = 0);
      beat pkt = new();
      int prior = tap.seen;
      bit [15:0] mirrored;
      bit bad;
      @(negedge clk);
      rst_n = 1; valid = 1; lanes = mask; data = value;
      @(posedge clk);
      if (!valid || !rst_n || $isunknown(q)) `uvm_fatal("SETUP", "invalid acceptance")
      writes++;
      pkt.strobe = lanes;
      pkt.payload = data;
      $display("BYT_PIN ns=%0d id=%0d lanes=%02b data=%04h old=%04h",
               $time, writes, lanes, data, q);
      observed.write(pkt);
      if (repeat_sample) observed.write(pkt);
      #1ns;
      valid = 0;
      mirrored = model.word0.get_mirrored_value();
      bad = (q !== mirrored || tap.seen != prior + 1);
      if (bad) errors++;
      $display("BYT_CHECK ns=%0d id=%0d q=%04h mirror=%04h reports=%0d bad=%0d",
               $time, writes, q, mirrored, tap.seen - prior, bad);
    endtask

    `include "byt-mask.sv"
    `include "byt-field.sv"
    `include "byt-repeat.sv"

    task run_phase(uvm_phase phase);
      bit [15:0] initial_mirror;
      phase.raise_objection(this);
      @(posedge clk);
      #1ns;
      initial_mirror = model.word0.get_mirrored_value();
      if (initial_mirror != 16'ha63c || q !== initial_mirror) `uvm_fatal("SETUP", "bad reset")
      $display("BYT_BEGIN ns=%0d case=%s fault=%0d whole=%0d toggle=%0d q=%04h mirror=%04h",
               $time, scenario, fault, whole, toggle_hi, q, initial_mirror);
      case (scenario)
        "byt-mask": check_mask();
        "byt-field": check_field();
        "byt-repeat": check_repeat();
        default: `uvm_fatal("SETUP", "unknown case")
      endcase
      phase.drop_objection(this);
    endtask

    function void check_phase(uvm_phase phase);
      int plan = scenario == "byt-field" ? 3 : 1;
      $display("RESULT writes=%0d predictions=%0d errors=%0d end_ns=%0d",
               writes, tap.seen, errors, $time);
      if (writes != plan || errors || tap.seen != writes)
        `uvm_error("BYTE_CHECK", $sformatf("prediction mismatch for %s", scenario))
    endfunction
  endclass

  initial run_test("byte_test");
  initial #80ns $fatal(1, "WATCHDOG byte prediction");
endmodule
