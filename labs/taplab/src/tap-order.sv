    // Both analysis writes are functions. Choose an explicit publication order
    // on the same simulated edge instead of relying on a process scheduling race.
    function void publish();
      if (scenario == "tap-order" && !fault) begin
        if (pop) out_ap.write({epoch,dout});
        if (push) in_ap.write({epoch,din});
      end else begin
        if (push) in_ap.write({epoch,din});
        if (pop) out_ap.write({epoch,dout});
      end
    endfunction

    function void write_axis(beat_t b);
      in_seen++;
      if (scenario == "tap-order")
        callback_q.push_back(b[31:0]);
      $display("TAP_CALL ns=%0d tick=%0d port=I data=%08h seen=%0d", $time,tick,b[31:0],in_seen);
    endfunction

    function void write_link(beat_t b);
      word_t head;
      out_seen++;
      if (scenario == "tap-order") begin
        if (callback_q.size() == 0)
          cb_extra++;
        else begin
          head = callback_q.pop_front();
          cb_pairs++;
          if (head != b[31:0]) cb_bad++;
        end
      end
      $display("TAP_CALL ns=%0d tick=%0d port=O data=%08h seen=%0d", $time,tick,b[31:0],out_seen);
    endfunction
