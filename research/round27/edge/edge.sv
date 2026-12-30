`timescale 1ns/1ps
module experiment;
  bit clk, rst, d;
  logic q, at_edge, after_zero, expected;
  int samples, changes;
  always #5 clk = ~clk;

  always @(posedge clk)
    if (rst) q <= 0;
    else     q <= d;

  initial begin
    for (int pattern = 0; pattern < 16; pattern++) begin
      if (pattern != 0) @(negedge clk);
      rst = 1;
      d = 0;
      @(posedge clk);
      expected = 0;
      for (int k = 0; k < 4; k++) begin
        @(negedge clk);
        rst = 0;
        d = pattern[3-k];
        @(posedge clk);
        at_edge = q;
        #0;
        after_zero = q;
        #1ns;
        $display("SAMPLE bits=%04b step=%0d edge_ns=%0d d=%b before=%b zero=%b after=%b read_ns=%0d",
                 pattern[3:0], k+1, $time-1, d, at_edge, after_zero, q, $time);
        if (at_edge !== expected || after_zero !== expected || q !== d)
          $fatal(1, "Unexpected observation");
        if (after_zero !== d) changes++;
        expected = d;
        samples++;
      end
    end
    if (samples != 64 || changes != 32) $fatal(1, "Incomplete vectors");
    $display("RESULT patterns=16 samples=%0d zero_diff=%0d", samples, changes);
    $finish;
  end
endmodule
