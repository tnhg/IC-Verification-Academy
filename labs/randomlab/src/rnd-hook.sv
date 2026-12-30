// A late callback can alter even a successful solve.
class hook_seq extends byte_seq;
  function void mid_do(uvm_sequence_item this_item);
    packet p;
    bit [7:0] solved;
    if (!$cast(p, this_item)) `uvm_fatal("CAST", "packet expected")
    solved = p.data;
    if (fault) p.data ^= 8'h01;
    $display("RND_MID ns=%0d before=%02h after=%02h", $time, solved, p.data);
  endfunction

  task body();
    packet p = new();
    bit ok;
    $display("RND_TRY ns=%0d mode=manual want=52", $time);
    start_item(p);
    ok = p.randomize() with { data == 8'h52; };
    $display("RND_RETURN ns=%0d ok=%0d data=%02h", $time, ok, p.data);
    if (!ok) `uvm_fatal("REQUIRED", "stop on unexpected failure after grant")
    finish_item(p);
  endtask
endclass
