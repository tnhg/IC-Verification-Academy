// Passive observation; no signal drive, no timing controls in the original processes.
    always @(posedge clk) begin
      if (!rst) begin
        if (vif_m0.awvalid && vif_m0.awready)
          $display("TAP ns=%0d port=m0 AW addr=%h",$time,vif_m0.awaddr);
        if (vif_m0.wvalid && vif_m0.wready)
          $display("TAP ns=%0d port=m0 W data=%h strb=%h",$time,vif_m0.wdata,vif_m0.wstrb);
        if (vif_m0.bvalid && vif_m0.bready)
          $display("TAP ns=%0d port=m0 B resp=%h",$time,vif_m0.bresp);
        if (vif_s0.awvalid && vif_s0.awready)
          $display("TAP ns=%0d port=s0 AW addr=%h",$time,vif_s0.awaddr);
        if (vif_s0.wvalid && vif_s0.wready)
          $display("TAP ns=%0d port=s0 W data=%h strb=%h",$time,vif_s0.wdata,vif_s0.wstrb);
        if (vif_s0.bvalid && vif_s0.bready)
          $display("TAP ns=%0d port=s0 B resp=%h",$time,vif_s0.bresp);
        if (vif_m0.arvalid && vif_m0.arready)
          $display("TAP ns=%0d port=m0 AR addr=%h",$time,vif_m0.araddr);
        if (vif_m0.rvalid && vif_m0.rready)
          $display("TAP ns=%0d port=m0 R data=%h",$time,vif_m0.rdata);
      end
    end
