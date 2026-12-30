    task check_mask();
      // The adapter must pass the actual sampled byte enables to RAL.
      adapter.force_low = fault;
      transfer(2'b10, 16'hc35a);
    endtask
