module experiment;
  int pending[$];
  int first, last;

  initial begin
    pending.push_back(11);
    pending.push_back(22);
    pending.push_front(33);
    first = pending.pop_front();
    last = pending.pop_back();
    $display("RESULT first=%0d last=%0d remaining=%0d",
             first, last, pending[0]);
    $finish;
  end
endmodule
