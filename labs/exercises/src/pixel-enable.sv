`timescale 1ns/1ps
module experiment;
  bit clk;
  bit [1:0] count;
  wire enable = &count;
  bit [3:0] issued, output_x;
  always #5 clk = ~clk;
  always @(posedge clk) begin
    count <= count + 1'b1;
    if (enable) begin
      issued <= issued + 1'b1;
      output_x <= issued;
    end
  end
  bit old_en;
  initial begin
    for (int n=1; n<=8; n++) begin
      @(posedge clk);
      old_en=enable;
      #1ps;
      $display("SAMPLE n=%0d before=%0b after=%0b issued=%0d x=%0d",n,old_en,enable,issued,output_x);
    end
    $display("RESULT sampled=%0b now=%0b issued=%0d x=%0d",old_en,enable,issued,output_x);
    $finish;
  end
endmodule
