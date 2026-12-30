// The depth-one FIFO rejects the second byte. Keep that byte for a retry.
task check_full();
  bit ok;
  octet v, held;
  $display("TLM_QUEUE ns=%0d size=%0d used=%0d", $time, slot.size(), slot.used());
  for (int i = 0; i < 2; i++) begin
    if (i == 0) #5ns;
    else #10ns;
    held = i == 0 ? 8'ha5 : 8'h3c;
    ok = slot.try_put(held);
    if (ok) accepted++;
    $display("TLM_OFFER ns=%0d api=try_put data=%02h ok=%0d used=%0d",
             $time, held, ok, slot.used());
  end
  #5ns;
  slot.get(v);
  sample("get", v, 1, slot.used());
  #1ns;
  if (!ok && !fault) begin
    ok = slot.try_put(held);
    if (ok) accepted++;
    $display("TLM_RETRY ns=%0d api=try_put data=%02h ok=%0d used=%0d",
             $time, held, ok, slot.used());
  end else
    $display("TLM_RETRY ns=%0d api=skip data=%02h ok=0 used=%0d", $time, held, slot.used());
  #1ns;
  if (slot.try_get(v)) sample("try_get", v, 1, slot.used());
  else $display("TLM_READ ns=%0d api=try_get ok=0 data=-- used=%0d same=0", $time, slot.used());
  #1ns;
  pending = slot.used();
endtask
