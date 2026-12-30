// Independent mode-0 master and a register scoreboard.
// All changes stay at least 0.5 ns away from a system-clock edge.
`timescale 1ns/1ps
module sweep;
  reg clk=0, rst=1, sw=0, cs_n=1, sclk=0, mosi=0;
  wire miso;
  wire [1:0] led;
  always #5 clk=~clk;
  baby_spi_top dut(clk,rst,sclk,cs_n,mosi,miso,sw,led);

  reg [7:0] bank [0:127];
  integer frames=0, writes=0, samples=0, pulses=0, cuts=0, exact=0, longs=0;
  reg [6:0] write_addr;
  reg [7:0] write_data;
  always @(posedge clk) begin
    #0.1;
    if (cs_n && miso!==1'bz) $fatal(1,"MISO not released");
    if (dut.reg_we===1'b1) begin
      pulses=pulses+1;
      write_addr=dut.reg_addr;
      write_data=dut.reg_wdata;
    end else if (dut.reg_we!==1'b0) $fatal(1,"Unknown write enable");
  end

  task automatic transfer(input bit rd, input [6:0] addr, input [7:0] data,
                          input integer n, input integer half_ns,input integer phase);
    integer k,old;
    reg [31:0] tx;
    reg want;
    begin
      tx={rd,addr,data,16'hba5e};
      old=pulses;
      @(negedge clk); #(phase+0.5);
      if (miso!==1'bz) $fatal(1,"Deselected preamble");
      cs_n=0;
      for(k=0;k<n;k=k+1)begin
        mosi=tx[31-k];
        #(half_ns);
        want=0;
        if(rd && k>=8 && k<16) want=bank[addr][15-k];
        if(miso!==want) $fatal(1,"MISO f=%0d n=%0d phase=%0d k=%0d got=%b want=%b",frames,n,phase,k,miso,want);
        sclk=1; samples=samples+1;
        #(half_ns); sclk=0;
      end
      #(half_ns);
      cs_n=1; mosi=0;
      #0.25;
      if (miso!==1'bz) $fatal(1,"MISO still driven after deselect");
      #(half_ns*2);
      if(!rd && n>=16)begin
        if(pulses!=old+1 || write_addr!==addr || write_data!==data)
          $fatal(1,"Bad commit f=%0d pulses=%0d addr=%h data=%h",frames,pulses-old,write_addr,write_data);
        writes=writes+1;
        if(addr==3) bank[addr]=data & 8'h03;
        if(addr>=4 && addr<=7) bank[addr]=data;
      end else if (pulses!=old) $fatal(1,"Spurious write f=%0d n=%0d",frames,n);
      if (led!==bank[3][1:0]) $fatal(1,"LED control");
      frames=frames+1;
      if(n<16) cuts=cuts+1;
      else if(n==16) exact=exact+1;
      else longs=longs+1;
    end
  endtask

  integer a,j,i,n,phase,rate,half_ns;
  initial begin
    for(a=0;a<128;a=a+1) bank[a]=0;
    bank[0]=8'hb5; bank[1]=8'h01;
    repeat(5)@(negedge clk);rst=0;
    repeat(5)@(negedge clk);
    // Toggle the serial pins without selecting any slave.
    #0.5;repeat(32)begin #40;mosi=~mosi;sclk=1;#40;sclk=0;end
    #80;
    if (pulses!=0) $fatal(1,"Write without chip select");
    for(a=0;a<128;a=a+1)begin
      transfer(0,a,8'hc3^a,16,40,a%10);
      transfer(1,a,8'h81,16,40,a%10);
      for(j=3;j<=7;j=j+1) transfer(1,j,8'h5a,16,40,j);
    end
    $display("MAP addresses=128 frames=%0d",frames);
    for(a=3;a<=7;a=a+1) for(i=0;i<=255;i=i+1)begin
      transfer(0,a,i,16,40,i%10);
      transfer(1,a,8'hff-i,16,40,i%10);
    end
    $display("DATA addresses=5 bytes=256 frames=%0d",frames);
    for(rate=0;rate<4;rate=rate+1)begin
      case(rate)
        0:half_ns=40;
        1:half_ns=43;
        2:half_ns=47;
        3:half_ns=160;
      endcase
      for(phase=0;phase<10;phase=phase+1) for(n=0;n<32;n=n+1)begin
        a=4+((n+phase)%4);
        transfer(0,a,8'ha5^phase^n,n,half_ns,phase);
        transfer(1,a,8'h5a,n,half_ns,phase);
        transfer(1,a,8'h96,16,half_ns,phase);
      end
      $display("BOUND half_ns=%0d phases=10 lengths=0..31 frames=%0d",half_ns,frames);
    end
    @(negedge clk);sw=1;
    repeat(4)@(negedge clk);bank[2]=1;
    transfer(1,2,0,16,40,0);
    @(negedge clk);rst=1;sw=0;
    repeat(4)@(negedge clk);rst=0;
    repeat(4)@(negedge clk);
    for(a=2;a<=7;a=a+1) bank[a]=0;
    for(a=2;a<=7;a=a+1) transfer(1,a,0,16,40,0);
    $display("SWEEP PASS frames=%0d cuts=%0d exact=%0d long=%0d checked_bits=%0d writes=%0d pulses=%0d",
             frames,cuts,exact,longs,samples,writes,pulses);
    $finish;
  end
endmodule
