`timescale 1ns/100ps
// No DUT drives or forces. Optionally change only the %t display convention.
module stamp;
`ifdef FORMAT_NS
  initial $timeformat(-9,0,"",0);
`endif
  integer count=0;
  always @(negedge tb_apb_i2s.free_clk)
    if (tb_apb_i2s.presetn && tb_apb_i2s.acc_pending &&
        tb_apb_i2s.acc_is_read && tb_apb_i2s.acc_check && count==0) begin
      $display("OBS read_ns=%0d real_ns=%0.1f fmt_t=%0t",$time,$realtime,$time);
      count=count+1;
    end
  always @(tb_apb_i2s.error)
    if (tb_apb_i2s.error>0)
      $display("OBS error_ns=%0d real_ns=%0.1f fmt_t=%0t",$time,$realtime,$time);
endmodule
