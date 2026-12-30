// Teaching fixture: incomplete operand. Kept separately from the executable driver.
module compile_attempt (
  input  logic valid, ready,
  output logic accepted
);
  assign accepted = valid && ;
endmodule
