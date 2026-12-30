`timescale 1ns/100ps
// Separate simulation root. No drives, force, random calls, or DUT edits.
// Change %t only and cross-check every APB read diagnostic with $realtime.
module format_ns;
  initial $timeformat(-9,0,"",0);
  always @(negedge tb_apb_i2s.free_clk) begin
    if (tb_apb_i2s.presetn && tb_apb_i2s.acc_pending &&
        tb_apb_i2s.acc_is_read && tb_apb_i2s.acc_check)
      $display("CLOCK_CHECK real_ns=%0.1f int_ns=%0d fmt_t=%0t addr=%08h data=%08h",
               $realtime,$time,$time,tb_apb_i2s.acc_addr,tb_apb_i2s.prdata);
  end
endmodule
