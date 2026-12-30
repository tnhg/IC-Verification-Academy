// One row for every system rising edge. No RTL signals drive the stimulus.
`timescale 1ns/1ps
module timeline;
  reg clk=0, rst=1, cs_n=1, sclk=0, mosi=0;
  wire miso;
  wire [1:0] led;
  always #5 clk=~clk;
  baby_spi_top dut(clk,rst,sclk,cs_n,mosi,miso,1'b0,led);

  integer t,first=-1,bad=0;
  reg [9:0] reference [0:844];
  reg we;
  reg [7:0] scratch;
  reg [9:0] expected;
  // The bus address and write payload are meaningful only during reg_we.
  task automatic drive(input integer start,input integer bits,input [23:0] payload);
    integer age;
    begin
      age=t-start;
      if (age>=0 && age<8*bits+4) begin
        cs_n=0;
        if (age<8*bits) begin
          sclk=age%8>=4;
          mosi=payload[23-age/8];
        end
      end
    end
  endtask

  initial begin
    $readmemb("expected.mem",reference);
    for(t=0;t<=844;t=t+1)begin
      rst=t<4;
      cs_n=1;sclk=0;mosi=0;
      drive(  8,16,24'h80_00_00); // read ID
      drive(152,15,24'h04_a5_00); // abort, last bit never sent
      drive(288,16,24'h84_00_00); // read SCRATCH0
      drive(432,24,24'h04_69_ff); // write 69 then eight extra clocks
      drive(640,24,24'h84_00_ff); // read plus zero trailer
      @(posedge clk); #1;
      we=dut.reg_we;
      scratch=dut.u_spi_regs.scratch0;
      expected=reference[t];
      $display("TRACE tick=%0d cs_n=%b sclk=%b mosi=%b miso=%b we=%b addr=%02h wd=%02h q=%02h em=%b ew=%b eq=%02h",
        t,cs_n,sclk,mosi,miso,we,we?dut.reg_addr:7'b0,we?dut.reg_wdata:8'b0,scratch,
        expected[9],expected[8],expected[7:0]);
      if(led!==0 || (^{we,scratch})===1'bx || (cs_n?miso!==1'bz:(miso!==0 && miso!==1)))
        $fatal(1,"Unexpected pin state tick=%0d",t);
      if(we && dut.reg_addr!==7'h04) $fatal(1,"Wrong address");
      if({miso,we,scratch}!==expected || (we && dut.reg_wdata!==8'h69))begin
        if(!bad)first=t;
        bad=bad+1;
      end
      @(negedge clk);
    end
    $display("CHECK samples=845 mismatches=%0d first=%0d",bad,first);
    if(bad) $fatal(1,"EARLY_WRITE first=%0d",first);
    $display("TIMELINE PASS");
    $finish;
  end
endmodule
