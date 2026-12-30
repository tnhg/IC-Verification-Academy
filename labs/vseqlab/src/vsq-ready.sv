// A write sequence may return before the write is visible to the reader.
class ready_plan extends coordinator;
  task body();
    w.start(writes,this);
    #1ns;
    r.check_empty = !fault;
    r.start(reads,this);
    // Verify the first attempt at the next actual read edge.
    @(r.bus.rmon_cb);
    #1ns;
    decide(1, nr==1);
    if (bad) recover(); // clean up the outstanding data after recording the error
  endtask
endclass
