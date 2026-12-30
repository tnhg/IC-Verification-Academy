// These two children are finite, unlike the original endless read generator.
class join_plan extends coordinator;
  task body();
    if (fault) begin
      fork
        w.start(writes,this);
        r.start(reads,this);
      join_any
    end else begin
      fork
        w.start(writes,this);
        r.start(reads,this);
      join
    end
    decide(w.get_sequence_state()==UVM_FINISHED &&
           r.get_sequence_state()==UVM_FINISHED, 1);
    // Observe the other branch even after a premature claim.
    r.wait_for_sequence_state(UVM_FINISHED);
    #1ns;
  endtask
endclass
