// Exactly one legal byte is allowed. Probe an impossible second byte.
class guard_seq extends byte_seq;
  task body();
    packet p = new();
    bit ok;
    $display("RND_TRY ns=%0d mode=manual want=34", $time);
    ok = p.randomize() with { data == 8'h34; };
    $display("RND_RETURN ns=%0d ok=%0d data=%02h", $time, ok, p.data);
    if (!ok) `uvm_fatal("FIRST", "required first byte has no solution")
    start_item(p);
    finish_item(p);

    #1ns;
    p.set_transaction_id(-1);
    $display("RND_TRY ns=%0d mode=manual want=f2", $time);
    ok = p.randomize() with { data == 8'hf2; };
    $display("RND_RETURN ns=%0d ok=%0d data=%02h", $time, ok, p.data);
    if (!ok && !fault) begin
      $display("RND_BLOCK ns=%0d reason=no_solution", $time);
      return;
    end
    // Controlled fault: consume a failed solve. Never do this in a real sequence.
    start_item(p);
    finish_item(p);
  endtask
endclass
