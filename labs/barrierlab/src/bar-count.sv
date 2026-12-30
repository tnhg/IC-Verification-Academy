    // An independent source observer arrives on the next source edge.
    // In the mutation this second SOURCE stands in for the destination.
    task second_observer(int turn);
      bit duplicate;
      @(source_sample);
      @(posedge clk_src);
      #1ns;
      duplicate = (scenario == "bar-count" && fault);
      $display("BAR_WAIT ns=%0d round=%0d waiters=%0d second_src=%0d",
               $time,turn,gate.get_num_waiters(),duplicate);
      if (duplicate) gate.wait_for();
    endtask

    task observe_destination(int turn, bit [7:0] expected);
      bit participate;
      @(posedge received);
      #1ns;
      if (data_out !== expected || !busy) `uvm_fatal("DUT","invalid delivery")
      last_seen = turn;
      participate = !(scenario == "bar-count" && fault);
      $display("BAR_DST ns=%0d round=%0d epoch=%0d data=%02h busy=%0d join=%0d waiters=%0d",
               $time,turn,epoch,data_out,busy,participate,gate.get_num_waiters());
      if (participate) gate.wait_for();
    endtask
