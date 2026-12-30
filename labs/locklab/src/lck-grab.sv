// A is already granted. B is waiting for an ordinary item grant.
// C must read before B overwrites A, without aborting A's in-flight write.
class queue_seq extends access_seq;
  function new(string name);
    super.new(name);
  endfunction
  task body();
    case (get_name())
      "A": send_one(1, 8'ha5);
      "B": send_one(1, 8'h3c);
      "C": begin
        if (!fault) take(1);
        send_one(0);
        if (!fault) release_access(1);
      end
    endcase
  endtask
endclass
