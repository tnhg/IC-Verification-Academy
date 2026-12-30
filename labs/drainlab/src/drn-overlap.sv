    task check_overlap();
      drain_ns(a, 8);
      drain_ns(b, 4);
      if (!fault) drain_ns(this, 4);
      send(a, 8'h35);
      fork
        begin #4ns; release_one(a); end
        begin #1ns; send(b, 8'h6c); #6ns; release_one(b); end
        begin #9ns; observe(8'h35); #5ns; observe(8'h6c); end
      join
    endtask
