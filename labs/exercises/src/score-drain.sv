module experiment;
  int expected[$];
  int accepted, matched, mismatches;

  task automatic send(input int datum);
    expected.push_back(datum);
    accepted++;
  endtask

  task automatic observe(input int datum);
    int predicted;
    if (expected.size() == 0) mismatches++;
    else begin
      predicted = expected.pop_front();
      if (predicted == datum) matched++;
      else mismatches++;
    end
  endtask

  initial begin
    send(5); send(8); send(13);
    observe(5); observe(8);
    $display("RESULT accepted=%0d matched=%0d mismatches=%0d pending=%0d",
             accepted, matched, mismatches, expected.size());
    $finish;
  end
endmodule
