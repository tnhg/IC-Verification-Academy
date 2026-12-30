module experiment;
  timeunit 1ns;
  timeprecision 1ps;
  bit clk;
  time stamp;
  string old_tag;
  always #5ns clk = ~clk;

  initial begin
    repeat (3) @(posedge clk);
    stamp = $time;
    old_tag = $sformatf("%0t ns", stamp);
    $display("EDGE n=3 raw=%0d scaled=%0t tag=[%s]", stamp, stamp, old_tag);

    $timeformat(-9, 2, " ns", 0);
    $display("SAME n=3 raw=%0d tag=[%0t] twice=[%0t ns]", $time, $time, $time);

    @(posedge clk);
    $display("RESULT old=[%s] fixed=[%0t] now=[%0t] gap_ns=%0d",
             old_tag, stamp, $time, $time-stamp);
    $finish;
  end
endmodule
