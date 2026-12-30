    task check_field();
      // build_phase uses whole = fault for this case.
      // Compare each partial write, then try a full overwrite.
      transfer(2'b01, 16'hd452);
      transfer(2'b10, 16'h7b89);
      transfer(2'b11, 16'h915e);
    endtask
