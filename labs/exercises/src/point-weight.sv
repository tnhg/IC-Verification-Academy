module experiment;
  bit bad;
  bit [1:0] pos;
  covergroup report_card;
    option.per_instance = 1;
    flag: coverpoint bad;
    where_seen: coverpoint pos { bins values[] = {[0:3]}; }
  endgroup

  initial begin
    report_card coverage;
    int flags, positions, overall;
    coverage = new();
    for (int i = 0; i < 2; ++i) begin
      bad = i[0];
      pos = i[1:0];
      coverage.sample();
    end
    flags = $rtoi(coverage.flag.get_inst_coverage());
    positions = $rtoi(coverage.where_seen.get_inst_coverage());
    overall = $rtoi(coverage.get_inst_coverage());
    if (flags != 100 || positions != 50 || overall != 75) $fatal(1,"coverage");
    $display("RESULT flag=%0d%% pos=%0d%% group=%0d%%",flags,positions,overall);
    $finish;
  end
endmodule
