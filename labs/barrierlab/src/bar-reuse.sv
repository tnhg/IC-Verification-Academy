    // Reuse ONE barrier for the two monitoring rounds.
    function void setup_gate();
      gate = new("both_domains",2);
      automatic_reset = !(scenario == "bar-reuse" && fault);
      gate.set_auto_reset(automatic_reset);
    endfunction

    task run_rounds();
      transfer(1,8'ha1,scenario == "bar-reset");
      if (scenario != "bar-count")
        transfer(2,8'hb2,0);
    endtask
