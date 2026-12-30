module experiment;
  logic [31:0] old_word, data, mask, merged, expected;
  logic [3:0] enable;
  integer n;
  initial begin
    old_word = 32'h11223344;
    data = 32'hdeadbeef;
    for (n = 0; n < 16; n++) begin
      enable = n[3:0];
      mask = {{8{enable[3]}}, {8{enable[2]}},
              {8{enable[1]}}, {8{enable[0]}}};
      merged = (old_word & ~mask) | (data & mask);
      expected = old_word;
      for (int i=0; i<4; i++)
        if (enable[i]) expected[i*8 +: 8] = data[i*8 +: 8];
      if (merged !== expected) $fatal(1, "mask %b", enable);
      $display("MERGE be=%b mask=%08h result=%08h", enable, mask, merged);
      if (n == 5)
        $display("RESULT be=%b mask=%08h merged=%08h", enable, mask, merged);
    end
    $finish;
  end
endmodule
