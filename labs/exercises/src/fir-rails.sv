`timescale 1ns/1ps
`include "fir4_pipeline.v"

// Four equal accepted samples fill a window. The 2x output gain is external.
module experiment;
  localparam integer N=4*65536;
  logic clk=0, rst=1, iv=0;
  logic signed [15:0] x=0;
  wire ir, ov;
  wire signed [15:0] y;
  wire signed [33:0] raw;
  fir4_pipeline dut(clk,rst,iv,ir,x,ov,1'b1,y,raw);
  always #5 clk=~clk;

  // Extend BEFORE doubling. The classroom truncation path drops the sign guard.
  wire signed [16:0] wide=$signed({y[15],y}) <<< 1;
  wire signed [15:0] narrow=wide[15:0];
  wire signed [16:0] late=narrow;
  wire signed [15:0] sat=wide>17'sd32767 ? 16'sh7fff :
                        wide< -17'sd32768 ? 16'sh8000 : narrow;
  function automatic integer src(input integer k);
    return (k<0 || k>=N) ? 0 : k/4-32768;
  endfunction
  function automatic integer weight(input integer k);
    return src(k)+3*src(k-1)+3*src(k-2)+src(k-3);
  endfunction
  function automatic bit mark(input integer v);
    return v==-32768 || v==32767 || (v>=-16386 && v<=-16383) ||
           (v>=16382 && v<=16385) || (v>=-1 && v<=1);
  endfunction

  integer k,w,want,v,gain,clipped,wrapped,s0,s1,s2;
  integer sent=0, received=0, dc=0, low=0, high=0, wrong=0;
  longint signed total=0;
  initial begin
    for (int n=0; n<N+3; ++n) begin
      @(negedge clk); rst=0; iv=n<N; x=src(n);
      @(posedge clk);
      k=n-2;
      if (ir!==1'b1 || ov!==(k>=0 && k<N)) $fatal(1,"Handshake n=%0d",n);
      if (iv) sent++;
      if (ov) begin
        w=weight(k);
        want=w<0 ? -((-w+7)/8) : w/8;
        if (raw!==w*4096 || y!==want) $fatal(1,"FIR output k=%0d",k);
        received++;
        total+=want;
        if (k%4==3) begin
          v=src(k);
          gain=2*v;
          clipped=gain>32767 ? 32767 : gain< -32768 ? -32768 : gain;
          wrapped=gain>32767 ? gain-65536 : gain< -32768 ? gain+65536 : gain;
          if (y!==v || wide!==gain || sat!==clipped || late!==wrapped)
            $fatal(1,"Gain path v=%0d",v);
          dc++;
          if (gain< -32768) low++;
          if (gain>32767) high++;
          if (sat!=late) wrong++;
          if (v==-16385) begin s0=wide; s1=late; s2=sat; end
          if (mark(v))
            $display("GAIN ns=%0d k=%0d y=%0d raw=%0d wide=%0d late=%0d sat=%0d",
                     $time,k,y,raw,wide,late,sat);
        end
      end
      #1;
      if (iv) begin
        if (dut.a!==src(n)+src(n-3) || dut.b!==src(n-1)+src(n-2) ||
            dut.sum!==weight(n)) $fatal(1,"First stage n=%0d",n);
        if (n%4==3 && mark(src(n)))
          $display("STAGE ns=%0d k=%0d x=%0d a=%0d b=%0d sum=%0d",
                   $time,n,x,dut.a,dut.b,dut.sum);
      end
    end
    if (sent!=N || received!=N || dc!=65536) $fatal(1,"Incomplete stream");
    $display("SWEEP sent=%0d received=%0d dc=%0d low=%0d high=%0d sum_y=%0d",
             sent,received,dc,low,high,total);
    $display("RESULT y=-16385 wide=%0d late=%0d sat=%0d wrong=%0d",s0,s1,s2,wrong);
    $finish;
  end
endmodule
