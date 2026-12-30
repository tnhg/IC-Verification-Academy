module experiment;
  logic [11:0] payload, window_bits;
  logic [15:0] storage;
  int counts [2];
  initial begin
    // SPI write, address 5, data 0xA6, high bit first.
    payload = {1'b0, 3'd5, 8'ha6};
    storage = {payload, 4'b0};
    window_bits = '0;
    for (int step = 1; step <= $bits(storage); step++) begin
      window_bits = {window_bits[10:0], storage[16-step]};
      $display("SHIFT sample=%0d bit=%0d window=%03h", step,
               storage[16-step], window_bits);
      if (step == $bits(payload)) counts[0] = window_bits;
      if (step == $bits(storage)) counts[1] = window_bits;
    end
    if (counts[0] !== 12'h5a6 || counts[1] !== 12'ha60) $fatal(1, "bit order");
    $display("RESULT bits=%0d storage=%0d first=%03h last=%03h",
             $bits(payload), $bits(storage), counts[0][11:0], counts[1][11:0]);
    $finish;
  end
endmodule
