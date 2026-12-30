class reader_seq extends access_seq;
  function new(string name);
    super.new(name);
  endfunction
  task body();
    $display("LCK_PARENT ns=%0d who=C linked=%0d", $time, get_parent_sequence() != null);
    send_one(0);
  endtask
endclass

class parent_seq extends access_seq;
  function new(string name);
    super.new(name);
  endfunction
  task body();
    reader_seq child = new("C");
    take();
    send_one(1, 8'ha5);
    fork
      begin
        if (fault) child.start(m_sequencer);
        else child.start(m_sequencer, this);
      end
      begin
        // Independent deadline releases the lock even if the child is blocked.
        #11ns;
        $display("LCK_LIMIT ns=%0d reads=%0d", $time, reads);
        release_access();
      end
    join
  endtask
endclass
