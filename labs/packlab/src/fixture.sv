`timescale 1ns/1ps
// Observe active edges and retain the last twelve MOSI bits.
module shift12(input logic clk, rst_n, selected, mosi,
               output logic [11:0] window, output logic [4:0] count);
  always_ff @(posedge clk)
    if (!rst_n) begin
      window <= 0;
      count <= 0;
    end else if (selected) begin
      window <= {window[10:0], mosi};
      count <= count + 1;
    end
endmodule

module fixture;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  bit clk, rst_n, selected, mosi, fault;
  logic [11:0] window;
  logic [4:0] count;
  bit [11:0] expected_pin, sampled;
  int seen, first_bad;
  string scenario;
  shift12 dut(clk, rst_n, selected, mosi, window, count);
  always #5ns clk = !clk;

  class command extends uvm_object;
    bit write;
    bit [2:0] address;
    bit [7:0] value;
    bit swap_rx;
    function new(string name = "command");
      super.new(name);
    endfunction
    function void do_pack(uvm_packer packer);
      super.do_pack(packer);
      packer.pack_field_int(!write, 1);
      packer.pack_field_int(address, 3);
      packer.pack_field_int(value, 8);
    endfunction
    function void do_unpack(uvm_packer packer);
      super.do_unpack(packer);
      write = !packer.unpack_field_int(1);
      read_fields(packer);
    endfunction
    `include "pck-swap.sv"
  endclass

  // Independent monitor. The first frame is preserved even if extra clocks follow.
  always @(posedge clk) if (rst_n && selected) begin
    int want;
    seen++;
    want = seen <= 12 ? int'(expected_pin[12-seen]) : -1;
    if (seen <= 12) sampled[12-seen] = mosi;
    if (first_bad == 0 && (seen > 12 || mosi != want)) first_bad = seen;
    $display("PCK_PIN ns=%0d edge=%0d got=%0d want=%0d", $time, seen, mosi, want);
  end

  class pack_test extends uvm_test;
    `uvm_component_utils(pack_test)
    command tx, rx;
    bit wire_bad, decoded_bad;
    int used;
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    `include "pck-order.sv"
    `include "pck-align.sv"

    task run_phase(uvm_phase phase);
      uvm_packer policy = new();
      bit bits[], observed[];
      byte unsigned octets[];
      bit [11:0] shown;
      int width, byte_bits, clocks;
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s", scenario)) `uvm_fatal("SETUP", "missing case")
      fault = $test$plusargs("FAULT");
      tx = new("tx");
      rx = new("rx");
      tx.write = 1;
      case (scenario)
        "pck-order": begin tx.address = 3; tx.value = 8'h96; end
        "pck-align": begin tx.address = 0; tx.value = 8'h01; end
        "pck-swap": begin tx.address = 2; tx.value = 8'ha7; end
        default: `uvm_fatal("SETUP", "unknown case")
      endcase
      rx.swap_rx = fault && scenario == "pck-swap";
      configure(policy);
      @(posedge clk);
      #1ns;
      rst_n = 1;
      if (window !== 0 || count !== 0) `uvm_fatal("SETUP", "bad reset")
      expected_pin = {!tx.write, tx.address, tx.value};
      $display("PCK_BEGIN ns=%0d case=%s fault=%0d write=%0d addr=%0d data=%02h expected=%03h",
               $time, scenario, fault, tx.write, tx.address, tx.value, expected_pin);
      width = tx.pack(bits, policy);
      byte_bits = tx.pack_bytes(octets, policy);
      if (width != 12 || bits.size() != width || byte_bits != width || octets.size() != 2)
        `uvm_fatal("SETUP", "unexpected pack size")
      for (int i=0; i<width; i++) shown[11-i] = bits[i];
      clocks = clock_count(octets.size(), byte_bits);
      $display("PCK_STREAM ns=%0d big=%0d bits=%0d raw=%03h bytes=%0d b0=%02h b1=%02h clocks=%0d",
               $time, policy.big_endian, width, shown, octets.size(), octets[0], octets[1], clocks);
      for (int i=0; i<clocks; i++) begin
        @(negedge clk);
        selected = 1;
        if (scenario == "pck-align") mosi = octets[i/8][7-(i%8)];
        else mosi = bits[i];
      end
      @(negedge clk);
      selected = 0;
      if ($isunknown({window,count}) || count != seen || seen != clocks)
        `uvm_fatal("SETUP", "pin monitor disagrees with shift register")
      wire_bad = seen != 12 || sampled != expected_pin || window != expected_pin;
      $display("PCK_FRAME ns=%0d count=%0d first=%03h last=%03h mismatch=%0d bad=%0d",
               $time, count, sampled, window, first_bad, wire_bad);
      observed = new[12];
      for (int i=0; i<12; i++) observed[i] = sampled[11-i];
      used = rx.unpack(observed, policy);
      decoded_bad = used != 12 || tx.write != rx.write || tx.address != rx.address || tx.value != rx.value;
      $display("PCK_DECODE ns=%0d swap=%0d used=%0d write=%0d addr=%0d data=%02h bad=%0d",
               $time, rx.swap_rx, used, rx.write, rx.address, rx.value, decoded_bad);
      phase.drop_objection(this);
    endtask

    function void check_phase(uvm_phase phase);
      $display("RESULT edges=%0d first_bad=%0d wire_bad=%0d decoded_bad=%0d end_ns=%0d",
               seen, first_bad, wire_bad, decoded_bad, $time);
      if (wire_bad || decoded_bad)
        `uvm_error("PACK_CHECK", $sformatf("frame contract failed for %s", scenario))
    endfunction
  endclass
  initial run_test("pack_test");
  initial #240ns $fatal(1, "WATCHDOG pack frame");
endmodule
