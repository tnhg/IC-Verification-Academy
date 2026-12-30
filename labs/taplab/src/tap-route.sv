    // Input and output have different subscribers. A surviving side branch
    // must not be taken as evidence that the intended FIFO also received data.
    function void connect_phase(uvm_phase phase);
      in_ap.connect(in_fifo.analysis_export);
      in_ap.connect(side_in);
      if (!(scenario == "tap-route" && fault))
        out_ap.connect(out_fifo.analysis_export);
      out_ap.connect(side_out);
    endfunction

    function bit route_lost();
      return in_ap.size() != 2 || out_ap.size() != 2 ||
             in_fifo.used() != in_seen || out_fifo.used() != out_seen;
    endfunction
