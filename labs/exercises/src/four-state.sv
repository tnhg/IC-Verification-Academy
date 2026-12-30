module experiment;
  logic [3:0] observed, expected;
  bit [3:0] as_bits;

  initial begin
    observed = 4'b10x1;
    expected = 4'b1001;
    as_bits = observed;
    $display("RESULT logical=%b case_eq=%b bits=%b",
             observed == expected, observed === expected, as_bits);
    $finish;
  end
endmodule
