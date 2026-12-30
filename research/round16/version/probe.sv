`timescale 1ns/1ps
// Isolated portability probe for the stock Accellera 2020.3.1 sources only.
`include "uvm_macros.svh"
module probe;
  import uvm_pkg::*;
  class cmd extends uvm_object;
    function new(string name="cmd");
      super.new(name);
    endfunction
    function void do_pack(uvm_packer packer);
      super.do_pack(packer);
      packer.pack_field_int(0, 1);
      packer.pack_field_int(3, 3);
      packer.pack_field_int(8'h96, 8);
    endfunction
  endclass
  initial begin
    cmd c = new();
    uvm_packer p = new();
    bit bits[];
    byte unsigned octets[];
    int n, m;
    n = c.pack(bits,p);
    m = c.pack_bytes(octets,p);
    $display("PORTABLE n=%0d bits=%0d m=%0d bytes=%0d", n, bits.size(), m, octets.size());
    if (n!=16 || m!=16 || bits.size()!=80 || octets.size()!=10)
      $fatal(1, "unexpected UVM pack layout");
    $finish;
  end
endmodule
