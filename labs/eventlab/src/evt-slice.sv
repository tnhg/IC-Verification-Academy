// Acknowledge the first pulse before 9 ns. The second releases a late waiter.
task check_slice();
  fork
    begin
      #5ns;
      emit(8'ha5);
      // One process fixes the order. The wait is after trigger at the same time.
      if (fault) begin
        $display("EVT_WAIT ns=%0d api=wait_trigger", $time);
        irq.wait_trigger();
      end else begin
        $display("EVT_WAIT ns=%0d api=wait_ptrigger", $time);
        irq.wait_ptrigger();
      end
      after_wake();
    end
    begin
      #9ns;
      overdue = (wakes == 0);
      $display("EVT_DEADLINE ns=%0d overdue=%0d", $time, overdue);
      #6ns;
      emit(8'h3c);
    end
  join
  #1ns;
endtask
