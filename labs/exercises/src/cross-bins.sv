module experiment;
  bit full, wr;

  covergroup attempts;
    depth_cp: coverpoint full;
    write_cp: coverpoint wr;
    pairs: cross depth_cp, write_cp;
  endgroup
  attempts cg;

  task automatic sample_pair(input bit f, input bit w);
    full = f;
    wr = w;
    cg.sample();
  endtask

  initial begin
    cg = new;
    sample_pair(0, 0);
    sample_pair(0, 1);
    sample_pair(1, 0);
    sample_pair(0, 1);
    $display("RESULT full=%0.0f%% write=%0.0f%% cross=%0.0f%%",
             cg.depth_cp.get_inst_coverage(), cg.write_cp.get_inst_coverage(),
             cg.pairs.get_inst_coverage());
    $finish;
  end
endmodule
