module experiment;
  // A winning line must be present. Other squares may be occupied too.
  function automatic logic has_line(input logic [8:0] board);
    logic [8:0] mask;
    mask = 9'b001010100;
    return (board & mask) == mask;
  endfunction

  initial begin
    logic hit, miss, unsure, other;
    hit     = has_line(9'b101010101);
    miss    = has_line(9'b000010100);
    unsure  = has_line(9'b00x010100);
    other = has_line(9'bx01010100);
    if ({hit,miss,unsure,other} !== 4'b10x1) $fatal(1,"line mask");
    $display("RESULT hit=%b miss=%b unsure=%b other=%b",hit,miss,unsure,other);
    $finish;
  end
endmodule
