// Consumer starts late. Its specification requires both bytes in order.
task check_data();
  bit [7:0] saved[$];
  bit [7:0] value;
  for (int i = 0; i < 2; i++) begin
    if (i == 0) #5ns;
    else #10ns;
    emit(i == 0 ? 8'ha5 : 8'h3c);
    if (!fault) saved.push_back(latest());
    $display("EVT_STORE ns=%0d depth=%0d latest=%02h", $time, saved.size(), latest());
  end
  #5ns;
  for (int i = 0; i < 2; i++) begin
    if (fault) begin
      $display("EVT_FETCH ns=%0d api=get_trigger_data", $time);
      value = latest();
    end else begin
      if (!saved.size()) `uvm_fatal("EMPTY", "missing saved byte")
      $display("EVT_FETCH ns=%0d api=pop_front", $time);
      value = saved.pop_front();
    end
    sample(value);
    #1ns;
  end
endtask
