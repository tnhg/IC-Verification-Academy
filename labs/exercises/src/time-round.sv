module experiment;
  timeunit 1ns;
  timeprecision 1ps;

  time whole;
  realtime fine;
  initial begin
    #1.5996ns;
    whole = $time;
    fine = $realtime;
    $display("SAMPLE rounded_ns=%0d measured_ps=%0d", whole, $rtoi(fine*1000.0+0.5));
    #400ps;
    $display("RESULT first_ns=%0d first_ps=%0d second_ns=%0d elapsed_ps=%0d",
             whole, $rtoi(fine*1000.0+0.5), $time,
             $rtoi(($realtime-fine)*1000.0+0.5));
    $finish;
  end
endmodule
