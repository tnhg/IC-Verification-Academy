module experiment;
  logic [7:0] tx, rx;
  logic parity, syndrome;
  bit collapsed;

  initial begin
    tx = 8'h96;
    parity = ^tx;
    rx = tx ^ 8'h28;
    syndrome = ^{rx, parity};
    $display("PAIR tx=%h rx=%h parity=%b syndrome=%b", tx, rx, parity, syndrome);
    if (rx !== 8'hbe || parity !== 0 || syndrome !== 0)
      $fatal(1, "double error fixture");

    rx[2] = 1'bx;
    syndrome = ^{rx, parity};
    collapsed = syndrome;
    if (syndrome !== 1'bx || collapsed !== 0)
      $fatal(1, "lost X before assignment");
    $display("RESULT raw=%b bit_copy=%b strict_pass=%b", syndrome, collapsed, syndrome === 1'b0);
    $finish;
  end
endmodule
