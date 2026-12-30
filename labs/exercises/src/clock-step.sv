module experiment;
  bit clk;
  logic [3:0] a, b;
  always #5 clk = ~clk;

  always @(posedge clk) begin
    a <= b;
    b <= a;
    $display("EDGE a=%0d b=%0d", a, b);
  end

  initial begin
    a = 2;
    b = 7;
    @(negedge clk);
    $display("RESULT a=%0d b=%0d", a, b);
    $finish;
  end
endmodule
