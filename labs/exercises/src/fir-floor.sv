`timescale 1ns/1ps
`include "fir4.sv"

// Two untouched upstream arithmetic cores. Compare two checker expressions.
module experiment;
  logic signed [15:0] x0,x1,x2,x3;
  wire signed [33:0] direct, optimized;
  fir_math #(.OPT(0)) a(x0,x1,x2,x3,direct);
  fir_math #(.OPT(1)) b(x0,x1,x2,x3,optimized);

  integer w, shifted, divided, save_shift, save_div;
  integer count=0, misses=0;
  integer neg[0:7], nonneg[0:7];
  longint signed total=0;
  initial begin
    for (int j=0; j<8; ++j) begin neg[j]=0; nonneg[j]=0; end
    // One window for every possible w = 8*q + r. A tap can add 1 or 3.
    for (int q=-32768; q<=32767; ++q)
      for (int r=0; r<8; ++r) if (q<32767 || r==0) begin
        x0=q+(r%3>=1 ? 1 : 0);  x3=q+(r%3==2 ? 1 : 0);
        x1=q+(r>=3 ? 1 : 0);    x2=q+(r>=6 ? 1 : 0);
        #1;
        w=8*q+r;
        if (w!==-262144+count || direct!==w*4096 || optimized!==direct)
          $fatal(1,"Wrong window w=%0d",w);
        shifted=direct >>> 15;
        divided=direct / 34'sd32768;
        if (shifted!==q || divided!==(q+((w<0 && r!=0) ? 1 : 0)))
          $fatal(1,"Wrong conversion w=%0d",w);
        if (divided!=shifted) misses++;
        if (w<0) neg[r]++; else nonneg[r]++;
        total+=shifted;
        count++;
        if (w==-9) begin save_shift=shifted; save_div=divided; end
        if (w==-262144 || (w>=-9 && w<=9) || w==262136)
          $display("POINT ns=%0d w=%0d taps=%0d,%0d,%0d,%0d raw=%0d shift=%0d div=%0d",
                   $time,w,x0,x1,x2,x3,direct,shifted,divided);
      end
    for (int j=0; j<8; ++j)
      $display("BIN r=%0d neg=%0d nonneg=%0d",j,neg[j],nonneg[j]);
    $display("SWEEP weights=%0d sum_y=%0d",count,total);
    $display("RESULT w=-9 shift=%0d div=%0d misses=%0d",save_shift,save_div,misses);
    $finish;
  end
endmodule
