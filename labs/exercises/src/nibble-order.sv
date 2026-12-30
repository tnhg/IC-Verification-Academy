module experiment;
  logic [7:0] data, swapped;

  initial begin
    data = 8'hB6;
    swapped = {data[3:0], data[7:4]};
    $display("RESULT original=%08b swapped=%08b", data, swapped);
    $finish;
  end
endmodule
