`timescale 1ns/1ps
// Independent classroom probe. No hierarchical reads of DUT state.
// The real APB4 transfer finishes on the access edge. After 1 ns we inspect IRQ.
module apbi2s_probe;
  localparam [6:0] CTRL=7'h04, STATUS=7'h0c, THRESH=7'h10, IRQ_EN=7'h14,
                   IRQ_PEND=7'h18, TXDATA=7'h1c, FORMAT=7'h28;
  localparam [31:0] W0=32'ha55a_8001, W1=32'h7e81_1234;
  reg clk=0, rst_n=1, sel=0, en=0, wr=0;
  reg [6:0] addr=0;
  reg [3:0] strb=0;
  reg [31:0] data=0;
  wire [31:0] rdata;
  wire req, ready, err, mclk, bclk, ws, sd, irq;
  apb_i2s dut(
    .pclk_i(clk), .presetn_i(rst_n), .pclk_en_o(req),
    .psel_i(sel), .penable_i(en), .paddr_i(addr), .pwrite_i(wr),
    .pwdata_i(data), .pstrb_i(strb), .pprot_i(3'b001), .psmode_i(1'b0),
    .pmaster_i(4'h1), .prdata_o(rdata), .pready_o(ready), .pslverr_o(err),
    .i2s_mclk_o(mclk), .i2s_bclk_o(bclk), .i2s_lrck_o(ws),
    .i2s_sd_o(sd), .i2s_sd_i(1'b0), .irq_o(irq));
  always #5 clk=~clk;
  function automatic integer tick;
    tick=($time+5)/10;
  endfunction

  integer n=0, bad=0, start_tick=0, samples=0, frames=0;
  task automatic apb(input bit write, input [6:0] a, input [31:0] word,
                     input [3:0] lanes, input bit want_irq);
    reg [31:0] actual;
    reg before_irq;
    begin
      @(negedge clk);
      addr=a; wr=write; strb=lanes; data=write ? word : 32'b0;
      sel=1; en=0;
      @(negedge clk);
      en=1;
      @(posedge clk);
      n=n+1;
      if ({req,ready,err}!==3'b110) $fatal(1,"APB handshaking failed");
      actual=write ? data : rdata;
      before_irq=irq;
      #1;
      $display("APB step=%0d tick=%0d wr=%b addr=%02h strb=%h data=%08h irq_pre=%b irq_post=%b",
               n,tick(),write,a,strb,actual,before_irq,irq);
      if (!write && actual!==word) begin
        $display("READ_MISMATCH step=%0d tick=%0d expected=%08h actual=%08h",n,tick(),word,actual);
        bad=bad+1;
      end
      if (irq!==want_irq) begin
        $display("IRQ_MISMATCH step=%0d tick=%0d expected=%b actual=%b",n,tick(),want_irq,irq);
        bad=bad+1;
      end
      @(negedge clk);
      sel=0; en=0; wr=0; strb=0; data=0; addr=0;
    end
  endtask

  // FORMAT=2: 32 ticks per channel, delay=1, left is [15:0].
  // PCLK / BCLK = 8. Check all 192 sample edges and the idle tail.
  always @(posedge bclk) begin : capture
    integer pos, k, frame_no;
    reg expected;
    reg [31:0] word;
    reg [15:0] channel;
    reg [15:0] reconstructed;
    reg [15:0] left_word;
    pos=samples%64;
    k=pos%32;
    frame_no=samples/64;
    if (!start_tick || tick()!=start_tick+4+8*samples || samples>192)
      $fatal(1,"BCLK sample index %0d at tick %0d (start %0d)",samples,tick(),start_tick);
    word=(frame_no==0) ? W0 : (frame_no==1) ? W1 : 32'b0;
    channel=(pos<32) ? word[15:0] : word[31:16];
    expected=(k>0 && k<=16) ? channel[16-k] : 1'b0;
    if (ws!==(pos>=32) || sd!==expected)
      $fatal(1,"SERIAL mismatch frame=%0d pos=%0d ws=%b sd=%b",frame_no,pos,ws,sd);
    if (k==0) reconstructed=0;
    if (k>0 && k<=16) reconstructed={reconstructed[14:0],sd};
    if (k==31 && pos<32) left_word=reconstructed;
    if (pos==63) begin
      frames=frames+1;
      $display("FRAME index=%0d first=%0d last=%0d left=%04h right=%04h word=%08h",frames,
               tick()-63*8,tick(),left_word,reconstructed,{reconstructed,left_word});
    end
    samples=samples+1;
  end

  initial begin
    #2 rst_n=0;
    repeat (4) @(negedge clk);
    rst_n=1;
    repeat (3) @(negedge clk);
    apb(0,FORMAT,  32'h2,0,0);
    apb(0,IRQ_PEND,32'h1,0,0); // TX_LOW while empty, masked
    apb(1,IRQ_EN,  32'h1,15,1);
    apb(1,TXDATA,  32'hfeed_0001,3,1); // a partial write is ignored
    apb(0,STATUS,  0,0,1);
    apb(1,THRESH,  1,15,1);
    apb(1,TXDATA,  W0,15,1);  // level 1 <= threshold 1
    apb(0,STATUS,  1,0,1);
    apb(1,TXDATA,  W1,15,0);
    apb(0,STATUS,  2,0,0);
    apb(1,CTRL,    3,15,0);
    start_tick=tick()+1;  // first frame boundary follows CTRL.EN
    apb(0,STATUS,  32'hc000_0001,0,1);
    apb(1,FORMAT,  32'h8,15,1);
    apb(0,FORMAT,  32'h2,0,1); // writes locked while running
    apb(1,IRQ_PEND,1,1,1);     // W1C cannot silence a live TX_LOW
    apb(1,IRQ_EN,  4,1,0);     // only TX_UNDER may raise IRQ now
    apb(0,IRQ_PEND,1,0,0);
    while(tick()<start_tick+512) @(negedge clk);
    apb(0,STATUS,  32'hc000_0000,0,0);
    apb(0,IRQ_PEND,1,0,0);
    // Tick T+1024 starts an empty third frame and completes W1C together.
    while(tick()<start_tick+1024-3) @(negedge clk);
    apb(1,IRQ_PEND,4,1,1);
    if (tick()!=start_tick+1024) $fatal(1,"W1C did not coincide with frame 3");
    apb(0,IRQ_PEND,5,0,1);
    apb(1,IRQ_PEND,4,1,0);     // clear again, without a concurrent event
    apb(0,IRQ_PEND,1,0,0);
    apb(1,CTRL,    0,15,0);
    while(tick()<start_tick+1536+16) @(negedge clk);
    apb(0,STATUS,  0,0,0);
    if ({bclk,ws,sd,mclk}!==4'b0100 || samples!=193 || frames!=3 || n!=25)
      $fatal(1,"Unexpected idle/samples/frames/accesses %b %0d %0d %0d",{bclk,ws,sd,mclk},samples,frames,n);
    $display("FINAL start=%0d transactions=%0d frames=%0d samples=%0d errors=%0d",start_tick,n,frames,samples,bad);
    if (bad) $fatal(1,"CLASSROOM_IRQ_CHECK");
    $display("PASS apbi2s_probe");
    $finish;
  end
  initial #25000 $fatal(1,"classroom timeout");
endmodule
