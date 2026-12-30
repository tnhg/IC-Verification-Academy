    task check_repeat();
      // High byte: W1T. Low byte: RW. There is only one clocked write.
      // Fault: publish the same sampled beat a second time.
      transfer(2'b11, 16'h1342, fault);
    endtask
