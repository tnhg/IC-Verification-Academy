`timescale 1ns/1ps
// One directed access. Compile the original lab_probe alongside this top.
// Inputs change at falling edges. Inspect handshakes at rising edges.
module tb_top;
  bit aclk, aresetn;
  always #5 aclk = ~aclk;

  axi_lite_if axi_if(aclk, aresetn);
  apb_if apb_if(aclk, aresetn);
  axi_to_apb_bridge dut(
    .aclk(aclk), .aresetn(aresetn),
    .s_axi_awaddr(axi_if.awaddr), .s_axi_awprot(axi_if.awprot),
    .s_axi_awvalid(axi_if.awvalid), .s_axi_awready(axi_if.awready),
    .s_axi_wdata(axi_if.wdata), .s_axi_wstrb(axi_if.wstrb),
    .s_axi_wvalid(axi_if.wvalid), .s_axi_wready(axi_if.wready),
    .s_axi_bresp(axi_if.bresp), .s_axi_bvalid(axi_if.bvalid),
    .s_axi_bready(axi_if.bready),
    .s_axi_araddr(axi_if.araddr), .s_axi_arprot(axi_if.arprot),
    .s_axi_arvalid(axi_if.arvalid), .s_axi_arready(axi_if.arready),
    .s_axi_rdata(axi_if.rdata), .s_axi_rresp(axi_if.rresp),
    .s_axi_rvalid(axi_if.rvalid), .s_axi_rready(axi_if.rready),
    .m_apb_paddr(apb_if.paddr), .m_apb_psel(apb_if.psel),
    .m_apb_penable(apb_if.penable), .m_apb_pwrite(apb_if.pwrite),
    .m_apb_pwdata(apb_if.pwdata), .m_apb_pstrb(apb_if.pstrb),
    .m_apb_prdata(apb_if.prdata), .m_apb_pready(apb_if.pready),
    .m_apb_pslverr(apb_if.pslverr)
  );

  int unsigned wr, stalls, elapsed;
  logic [31:0] addr, payload;
  logic [1:0] sampled_resp;
  wire [1:0] actual_resp = wr ? axi_if.bresp : axi_if.rresp;
  wire [31:0] apb_data = wr ? apb_if.pwdata : apb_if.prdata;

  // lab_probe checks the protocol and error mapping independently.
  // Also verify this implementation forwards captured PRDATA on an error.
  // Such a word is diagnostic only; a client must still handle SLVERR.
  task automatic observe_response(input bit accept);
    @(posedge aclk);
    if ({axi_if.bvalid, axi_if.rvalid} !== {wr[0], !wr} ||
        {axi_if.bready, axi_if.rready} !== {accept && wr, accept && !wr} ||
        actual_resp !== sampled_resp || (!wr && axi_if.rdata !== payload))
      $fatal(1, "DIRECTED_FAIL AXI response channel, stability or data");
    if (!accept && sampled_resp === 2'b10)
      $display("HOLD ns=%0d resp=%02b ready=0", $time, actual_resp);
  endtask

  initial begin
    if (!$value$plusargs("WRITE=%d", wr) || !$value$plusargs("STALLS=%d", stalls) ||
        !$value$plusargs("ADDRESS=%h", addr))
      $fatal(1, "DIRECTED_FAIL missing request");
    if (wr > 1 || stalls > 8 || $isunknown(addr) || addr[1:0] != 0)
      $fatal(1, "DIRECTED_FAIL invalid request");
    payload = wr ? (32'ha5c30000 ^ addr) : 32'hdeadbeef;

    axi_if.awvalid = 0; axi_if.wvalid = 0; axi_if.arvalid = 0;
    axi_if.bready = 0; axi_if.rready = 0;
    axi_if.awprot = 0; axi_if.arprot = 0;
    axi_if.awaddr = 0; axi_if.araddr = 0;
    axi_if.wstrb = 0; axi_if.wdata = 0;
    apb_if.pready = 1; apb_if.pslverr = 0; apb_if.prdata = 0;
    repeat (10) @(negedge aclk);
    aresetn = 1;

    // Same one-outstanding, word-aligned, concurrent AW/W subset as the UVM lab.
    @(negedge aclk);
    if (wr) begin
      axi_if.awaddr = addr; axi_if.wdata = payload; axi_if.wstrb = 4'hf;
      axi_if.awvalid = 1; axi_if.wvalid = 1;
    end else begin
      axi_if.araddr = addr; axi_if.arvalid = 1;
    end
    do @(posedge aclk); while ((wr ? axi_if.awready : axi_if.arready) !== 1'b1);
    if (wr && axi_if.wready !== 1'b1)
      $fatal(1, "DIRECTED_FAIL write channels split");
    $display("REQUEST ns=%0d write=%0d addr=%08h", $time, wr, addr);

    @(negedge aclk);
    axi_if.awvalid = 0; axi_if.wvalid = 0; axi_if.arvalid = 0;
    @(posedge aclk);
    if ({apb_if.psel, apb_if.penable} !== 2'b10)
      $fatal(1, "DIRECTED_FAIL setup");
    $display("SETUP ns=%0d write=%0b addr=%08h", $time, apb_if.pwrite, apb_if.paddr);

    // Only ACCESS cycles with PREADY low count as waits.
    repeat (stalls) begin
      @(negedge aclk);
      apb_if.pready = 0;
      @(posedge aclk);
      if ({apb_if.psel, apb_if.penable, apb_if.pready} !== 3'b110)
        $fatal(1, "DIRECTED_FAIL wait");
      elapsed++;
      $display("WAIT ns=%0d n=%0d ready=0", $time, elapsed);
    end
    @(negedge aclk);
    apb_if.pready = 1; apb_if.pslverr = 1;
    if (!wr) apb_if.prdata = payload;
    @(posedge aclk);
    if ({apb_if.psel, apb_if.penable, apb_if.pready, apb_if.pslverr} !== 4'b1111 ||
        apb_data !== payload || elapsed != stalls)
      $fatal(1, "DIRECTED_FAIL completion or data");
    $display("COMPLETE ns=%0d data=%08h ready=1 pslverr=1", $time, apb_data);

    // Drop the slave inputs and hold the AXI response for two extra cycles.
    @(negedge aclk);
    apb_if.pslverr = 0; apb_if.prdata = 0;
    sampled_resp = actual_resp;
    $display("RESPONSE ns=%0d write=%0d resp=%02b", $time, wr, sampled_resp);
    repeat (2) observe_response(0);
    @(negedge aclk);
    axi_if.bready = wr; axi_if.rready = !wr;
    observe_response(1);
    @(negedge aclk);
    axi_if.bready = 0; axi_if.rready = 0;
    repeat (2) begin
      @(posedge aclk);
      if ({axi_if.bvalid, axi_if.rvalid, apb_if.psel, apb_if.penable} !== 4'b0000)
        $fatal(1, "DIRECTED_FAIL duplicate response or extra transfer");
    end
    $display("RESULT waits=%0d holds=2 resp=%02b idle=1", elapsed, sampled_resp);
    $finish;
  end

  initial #500 $fatal(1, "DIRECTED_FAIL timeout");
endmodule
