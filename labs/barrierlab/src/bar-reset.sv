    // The first transfer is in flight when the shared reset is asserted.
    // Reset the software rendezvous as a separate, explicit action.
    task cancel_transfer(int turn);
      @(source_sample);
      @(posedge clk_dst);
      #1ns;
      rst_n = 0;
      epoch++;
      cancelled++;
      $display("BAR_DROP ns=%0d round=%0d epoch=%0d waiters=%0d",
               $time,turn,epoch,gate.get_num_waiters());
      gate.reset(1);
      #10.5ns;
      if (busy !== 0 || received !== 0) `uvm_fatal("DUT","reset failed")
      rst_n = 1;
    endtask

    function bit accept_return(int origin);
      if (scenario == "bar-reset" && fault) return 1;
      return origin == epoch;
    endfunction
