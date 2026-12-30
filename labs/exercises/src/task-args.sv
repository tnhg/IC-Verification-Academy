module experiment;
  int original, total;

  task automatic accumulate(input int value, ref int sum);
    value++;
    sum += value;
  endtask

  initial begin
    original = 3;
    total = 10;
    accumulate(original, total);
    accumulate(original, total);
    $display("RESULT original=%0d total=%0d", original, total);
    $finish;
  end
endmodule
