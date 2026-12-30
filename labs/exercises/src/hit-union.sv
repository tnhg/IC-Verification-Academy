module experiment;
  logic [7:0] hits [3];
  logic [7:0] seen, trusted;
  bit [2:0] passed;
  int total;
  initial begin
    hits[0] = 8'b00001111;
    hits[1] = 8'b00111100;
    hits[2] = 8'b11000000;
    passed = 3'b011;
    seen = '0;
    trusted = '0;
    total = 0;
    foreach (hits[i]) begin
      if ($isunknown(hits[i])) $fatal(1, "unknown hit vector");
      total += $countones(hits[i]);
      seen |= hits[i];
      if (passed[i]) trusted |= hits[i];
      $display("RUN i=%0d ok=%0d seen=%02h trusted=%02h", i, passed[i], seen, trusted);
    end
    if (total != 10 || seen !== 8'hff || trusted !== 8'h3f) $fatal(1, "bad merge");
    $display("RESULT total=%0d unique=%0d trusted=%0d missing=%02h",
             total, $countones(seen), $countones(trusted), ~trusted);
    $finish;
  end
endmodule
