`timescale 1ns/1ps
module gap;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  class item extends uvm_object;
    bit [7:0] stamp;
    `uvm_object_utils_begin(item)
`ifdef OMIT
      `uvm_field_int(stamp)
`else
      `uvm_field_int(stamp, UVM_DEFAULT)
`endif
    `uvm_object_utils_end
    function new(string name="item"); super.new(name); endfunction
  endclass
  initial begin
    item a,b;
    a=new(); b=new();
    b.copy(a);
    $finish;
  end
endmodule
