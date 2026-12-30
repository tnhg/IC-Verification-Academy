// The previous round is complete. Arm before the second pulse.
task check_reset();
  #5ns;
  emit(8'ha5);
  #3ns;
  $display("EVT_STATE ns=%0d on=%0d", $time, irq.is_on());
  if (!fault) irq.reset();
  $display("EVT_ARM ns=%0d reset=%0d on=%0d has_data=%0d",
           $time, !fault, irq.is_on(), irq.get_trigger_data() != null);
  fork
    begin
      #2ns;
      $display("EVT_WAIT ns=%0d api=wait_on", $time);
      irq.wait_on();
      after_wake();
    end
    begin
      #7ns;
      emit(8'h3c);
    end
  join
  #1ns;
endtask
