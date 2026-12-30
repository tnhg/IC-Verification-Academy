    // One outstanding read-ahead slot. No concurrent or blocked getters.
    // flush removes items still in the FIFO, not a beat held by its consumer.
    task read_ahead();
      beat_t reply;
      if (rst) begin
        in_fifo.flush();
        out_fifo.flush();
        if (!fault) held = 0;
      end else begin
        if (out_fifo.try_get(reply)) begin
          if (!held) `uvm_fatal("SETUP","no prefetched input")
          fifo_pairs++;
          if (saved[31:0] != reply[31:0]) fifo_bad++;
          if (saved[39:32] != reply[39:32]) cross_epoch++;
          held = 0;
        end
        if (!held && in_fifo.used() > 0) begin
          in_fifo.get(saved);
          held = 1;
        end
      end
    endtask
