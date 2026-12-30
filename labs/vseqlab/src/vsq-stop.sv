// A cancelled child has left its body without issuing a transaction.
class stop_plan extends coordinator;
  task body();
    bit claimed;
    r.park=1;
    fork
      w.start(writes,this);
      r.start(reads,this);
    join_none
    #31ns; // timeout while the reader is parked before start_item
    r.kill();
    r.wait_for_sequence_state(UVM_FINISHED | UVM_STOPPED);
    #1ns;
    if (fault)
      claimed = (r.get_sequence_state() & (UVM_FINISHED | UVM_STOPPED)) != 0;
    else
      claimed = r.get_sequence_state()==UVM_FINISHED;
    decide(0, claimed); // the original child must not be credited
    recover(); // fresh reader, separate from the cancelled request
  endtask
endclass
