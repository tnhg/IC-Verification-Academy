// Two checks must consume two distinct entries, in arrival order.
task check_peek();
  octet v;
  $display("TLM_QUEUE ns=%0d size=%0d used=%0d", $time, ordered.size(), ordered.used());
  for (int i = 0; i < 2; i++) begin
    if (i == 0) #5ns;
    else #10ns;
    v = i == 0 ? 8'ha5 : 8'h3c;
    ordered.put(v);
    accepted++;
    $display("TLM_OFFER ns=%0d api=put data=%02h ok=1 used=%0d", $time, v, ordered.used());
  end
  #5ns;
  if (fault) begin
    ordered.peek(v);
    sample("peek", v, 0, ordered.used());
  end else begin
    ordered.get(v);
    sample("get", v, 1, ordered.used());
  end
  #1ns;
  ordered.get(v);
  sample("get", v, 1, ordered.used());
  #1ns;
  pending = ordered.used();
endtask
