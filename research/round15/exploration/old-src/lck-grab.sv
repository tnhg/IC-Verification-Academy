// A holds the resource. B requests a maintenance write first.
// C must read the value immediately after A releases it.
class queue_seq extends access_seq;
  function new(string name);
    super.new(name);
  endfunction
  task body();
    case (get_name())
      "A": begin
        take();
        send_one(1, 8'ha5);
        #1ns;
        release_access();
      end
      "B": begin
        take();
        send_one(1, 8'h3c);
        release_access();
      end
      "C": begin
        take(!fault);
        send_one(0);
        release_access(!fault);
      end
    endcase
  endtask
endclass
