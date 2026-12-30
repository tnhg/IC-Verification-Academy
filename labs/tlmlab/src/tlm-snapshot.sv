// One monitor object is filled twice. Publish a stable copy on each write.
task check_snapshot();
  stamp live = new("live");
  stamp item, saved;
  int depth;
  bit stored;
  $display("TLM_QUEUE ns=%0d size=%0d used=%0d", $time, seen.size(), seen.used());
  for (int i = 0; i < 2; i++) begin
    if (i == 0) #5ns;
    else #10ns;
    live.data = i == 0 ? 8'ha5 : 8'h3c;
    if (fault) item = live;
    else if (!$cast(item, live.clone())) `uvm_fatal("CLONE", "stamp required")
    depth = seen.used();
    ap.write(item);
    stored = seen.used() == depth + 1;
    if (stored) accepted++;
    $display("TLM_OFFER ns=%0d api=write data=%02h ok=%0d used=%0d shared=%0d",
             $time, item.data, stored, seen.used(), item == live);
  end
  #5ns;
  seen.get(saved);
  sample("get", saved.data, 1, seen.used());
  #1ns;
  seen.get(item);
  sample("get", item.data, 1, seen.used(), item == saved);
  #1ns;
  pending = seen.used();
endtask
