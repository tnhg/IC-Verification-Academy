// An isolated diagnostic: every line uses the same time and the same scope.
module experiment;
  timeunit 1ns;
  timeprecision 1ps;
  task automatic readback(input string label);
    $display("%s raw=%0d padded=[%t] compact=[%0t] real=[%0t] literal=[%0t ns]",
             label, $time, $time, $time, $realtime, $time);
  endtask
  initial begin
    #25ns;
    readback("DEFAULT");
    $timeformat(-9, 2, " ns", 12);
    readback("NS");
    $timeformat(-12, 0, " ps", 12);
    readback("PS");
    $timeformat(-12, 0, "", 0);
    readback("BARE");
    $timeformat(-9, 0, "", 0);
    readback("SCOPE_MATCH");
    $display("RESULT raw=%0d", $time);
    $finish;
  end
endmodule
