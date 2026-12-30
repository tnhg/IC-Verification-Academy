    task check_path();
      // Only A sends. B is idle in both runs.
      if (fault) drain_ns(b, 8);
      else       drain_ns(a, 8);
      send(a, 8'h35);
      fork
        begin #4ns;  release_one(a); end
        begin #10ns; observe(8'h35); end
      join
    endtask
