module experiment;
  int ordered[$], reversed[$];
  int front_diff, returned_diff;
  int from_head, from_tail;

  task automatic offer(input int id);
    ordered.push_back(id);
    reversed.push_front(id);
    if (ordered[0] != reversed[0]) front_diff++;
    $display("PUT id=%0d heads=%0d,%0d",id,ordered[0],reversed[0]);
  endtask
  task automatic retire_one();
    if (!ordered.size() || !reversed.size()) $fatal(1,"empty");
    from_head = ordered.pop_front();
    from_tail = reversed.pop_back();
    if (from_head != from_tail) returned_diff++;
    $display("GET values=%0d,%0d",from_head,from_tail);
  endtask

  initial begin
    offer(1);
    offer(2);
    retire_one();
    offer(3);
    retire_one();
    retire_one();
    if (ordered.size() || reversed.size()) $fatal(1,"leftover");
    $display("RESULT front_diff=%0d returned_diff=%0d",front_diff,returned_diff);
    $finish;
  end
endmodule
