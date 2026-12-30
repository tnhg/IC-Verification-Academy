`timescale 1ns/1ps
// Clock-by-clock measurements from the pinned depth-two RTL, with no reads.
// Sample the assertion at rising edges. AFTER is a separate diagnostic observation.
module witness;
  reg clk=0, rst_n=0, wr_en=0, rd_en=0;
  reg [7:0] wr_data=0;
  wire [7:0] rd_data;
  wire [1:0] count;
  wire full, empty;
  sync_fifo #(.DEPTH(2), .DATA_W(8)) dut (.*);
  always #5 clk = !clk;
  integer n, mask, t;
  reg [1:0] before_count;
  reg before_full;
  initial begin
    for (n=2; n<=6; n=n+1) begin
      for (mask=0; mask<(1<<n); mask=mask+1) begin
        @(negedge clk);
        rst_n=0; wr_en=0; wr_data=0;
        @(posedge clk); #1;
        if ({count,full,empty,rd_data} !== 12'h100) $fatal(1,"Reset failed");
        for (t=1; t<=n; t=t+1) begin
          @(negedge clk);
          rst_n=1; wr_en=mask[n-t]; wr_data=8'hA0+t;
          @(posedge clk);
          before_count=count; before_full=full;
          #1;
          $display("TRACE n=%0d mask=%0d t=%0d wr=%b pre=%0d full=%b after=%0d",n,mask,t,wr_en,before_count,before_full,count);
        end
      end
    end
    $display("DONE paths=124 edges=640");
    $finish;
  end
endmodule
