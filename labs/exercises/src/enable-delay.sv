module experiment;
  bit clk, en, input_half, line, en_d;
  bit [1:0] direct, delayed;

  always #5 clk = ~clk;
  always @(posedge clk) begin
    if (en) line <= input_half;
    en_d <= en;
    if (en)   direct  <= {direct[0], line};
    if (en_d) delayed <= {delayed[0], line};
    $display("SAMPLE en=%b en_d=%b line=%b", en, en_d, line);
  end

  initial begin
    en = 1; input_half = 0;
    @(negedge clk); en = 0;
    @(negedge clk); en = 1; input_half = 1;
    @(negedge clk); en = 0;
    @(negedge clk);
    if (direct !== 2'b00 || delayed !== 2'b01)
      $fatal(1, "unexpected pipeline sample");
    $display("RESULT direct=%b delayed=%b", direct, delayed);
    $finish;
  end
endmodule
