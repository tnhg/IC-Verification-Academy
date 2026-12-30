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

  // Two equal-strength drivers on a separate resolved wire.
  logic peer_en=0, peer_data=0;
  wire peer = peer_en ? peer_data : 1'bz;
  tri shared_line;
  assign shared_line = miso;
  assign shared_line = peer;
  localparam logic [7:0] ID = 8'hb5;
  int overlap=0, wrong=0, binary=0;
  bit captured;

  initial begin
    #40 rst=0;
    #40 cs_n=0;
    for (int k=0; k<16; k++) begin
      mosi=(k==0);                     // Read ID via 16'h8000
      peer_en=(k>=9 && k<=12);         // Four deliberate overlaps
      peer_data=(k>=11);
      #40 sclk=1;
      #1;
      if (k>=8) begin
        captured=shared_line;
        if (!cs_n && peer_en) overlap++;
        if (shared_line !== ID[15-k]) wrong++;
        if (captured != ID[15-k]) binary++;
        $display("BIT ns=%0d pos=%0d pin=%b peer=%b bus=%b bit=%b",$time,15-k,miso,peer,shared_line,captured);
        if (miso !== ID[15-k]) $fatal(1,"Unexpected ID bit");
      end
      #39 sclk=0;
    end
    #40 cs_n=1;
    #1;
    if (miso !== 1'bz || shared_line !== 1'bz) $fatal(1,"Expected idle Z");
    #9 peer_en=1; peer_data=1;
    #1;
    $display("HANDOFF ns=%0d pin=%b peer=%b bus=%b",$time,miso,peer,shared_line);
    if (miso !== 1'bz || shared_line !== 1'b1) $fatal(1,"Handoff");
    $display("RESULT overlap=%0d wrong=%0d binary=%0d",overlap,wrong,binary);
    $finish;
  end
endmodule
