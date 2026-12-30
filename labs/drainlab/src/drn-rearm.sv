    task check_rearm();
      uvm_component next_owner;
      if (fault) next_owner = this;
      else       next_owner = a;
      drain_ns(a, 8);
      send(a, 8'h35);
      fork
        begin
          #4ns; release_one(a);
          #5ns; send(next_owner, 8'h6c);
          #1ns; release_one(next_owner);
        end
        begin #6ns; observe(8'h35); #11ns; observe(8'h6c); end
      join
    endtask
