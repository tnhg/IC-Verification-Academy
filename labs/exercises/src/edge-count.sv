module experiment;
  bit clk, valid, ready;
  int transfers;
  always #5 clk = ~clk;

  always @(posedge clk)
    if (valid && ready) transfers++;

  initial begin
    valid = 1; ready = 0;
    repeat (2) @(negedge clk);
    ready = 1;
    repeat (2) @(negedge clk);
    valid = 0;
    @(negedge clk);
    $display("RESULT transfers=%0d", transfers);
    $finish;
  end
endmodule
