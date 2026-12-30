// A must read its own write before B may change the same register.
class pair_seq extends access_seq;
  function new(string name);
    super.new(name);
  endfunction
  task body();
    if (get_name() == "A") begin
      take();
      send_one(1, 8'ha5);
      if (fault) release_access();
      #1ns;
      send_one(0);
      if (!fault) release_access();
    end else begin
      send_one(1, 8'h3c);
    end
  endtask
endclass
