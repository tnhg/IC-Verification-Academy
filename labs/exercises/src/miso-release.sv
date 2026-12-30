`timescale 1ns/1ps
`include "spi_slave.v"
`include "spi_regs.v"
`include "baby_spi_top.v"

module experiment;
  logic clk=0, rst=1, cs_n=1, sclk=0, mosi=0;
  wire miso;
  wire [1:0] led;
  always #5 clk = ~clk;
  baby_spi_top dut(clk,rst,sclk,cs_n,mosi,miso,1'b0,led);

  // Only the monitor copy can be corrupted. The DUT stays untouched.
  logic inject=0, forced_value=0;
  wire watched = inject ? forced_value : miso;
  int loose=0, binary=0, strict=0;
  task automatic sample(input logic want);
    bit data_bit, want_bit;
    data_bit = watched;
    want_bit = want;
    if (watched != want) loose++;
    if (data_bit != want_bit) binary++;
    if (watched !== want) strict++;
    $display("OBS ns=%0d cs_n=%b pin=%b seen=%b want=%b bits=%b%b neq=%b strict=%b",
             $time,cs_n,miso,watched,want,data_bit,want_bit,watched!=want,watched!==want);
    if (miso !== want) $fatal(1,"Unexpected DUT pin");
  endtask

  initial begin
    #40 rst=0;
    #40 cs_n=0;
    // MOSI = 16'h8000. Read ID. Sample after the first header and data rises.
    for (int k=0; k<16; k++) begin
      mosi=(k==0);
      #40 sclk=1;
      #1;
      if (k==0) sample(1'b0);
      if (k==8) sample(1'b1);
      #39 sclk=0;
    end
    #40 cs_n=1;
    #1 sample(1'bz);
    #9 inject=1; forced_value=0;
    #1 sample(1'bz);
    #9 forced_value=1;
    #1 sample(1'bz);
    #9 inject=0;
    #1 sample(1'bz);
    $display("RESULT loose=%0d binary=%0d strict=%0d",loose,binary,strict);
    $finish;
  end
endmodule
