// Classroom monitor. Observe only ports of the unmodified SPI master.
`timescale 1ns/1ps
module observe_byte #(parameter integer MODE=3)(output bit done);
  localparam bit IDLE=MODE>=2, PHASE=MODE%2;
  bit clk, rst_n, valid, active;
  logic [7:0] tx;
  wire ready, rx_valid, sclk, mosi;
  wire [7:0] rx;
  integer starts, edges, samples, strobes;
  integer accept_ns, first_ns, sample_ns, last_ns, strobe_ns;
  logic [7:0] reply, captured;
  logic [15:0] pins;
  always #5 clk = ~clk;
  SPI_Master #(.SPI_MODE(MODE),.CLKS_PER_HALF_BIT(4)) dut (
    .i_Clk(clk), .i_Rst_L(rst_n), .i_TX_Byte(tx), .i_TX_DV(valid),
    .o_TX_Ready(ready), .o_RX_DV(rx_valid), .o_RX_Byte(rx),
    .o_SPI_Clk(sclk), .o_SPI_MOSI(mosi), .i_SPI_MISO(mosi)
  );

  always @(posedge clk) if (valid && ready) begin
    accept_ns=$time;
    starts++;
  end
  always @(sclk) if (active) begin
    if (edges==0) first_ns=$time;
    if (sclk !== (IDLE ^ !(edges%2))) $fatal(1,"Unexpected serial clock");
    if ($time != first_ns+40*edges) $fatal(1,"Irregular serial clock");
    pins[15-edges]=mosi;
    edges++;
    if ((sclk!=IDLE) == !PHASE) begin
      if (samples==0) sample_ns=$time;
      last_ns=$time;
      if (mosi !== tx[7-samples]) $fatal(1,"MOSI mismatch");
      captured[7-samples]=mosi;
      samples++;
    end
  end
  always @(posedge rx_valid) if (rst_n) begin
    if (!active) $fatal(1,"RX_DV outside a frame");
    strobe_ns=$time;
    strobes++;
    #1;
    reply=rx;
    if (reply!==tx) $fatal(1,"RX mismatch");
    @(negedge rx_valid);
    if ($time-strobe_ns!=10) $fatal(1,"RX_DV pulse width");
  end

  initial begin
    repeat(4) @(negedge clk);
    rst_n=1;
    repeat(4) @(negedge clk);
    for (integer word=0;word<256;word++) begin
      if (ready!==1 || sclk!==IDLE) $fatal(1,"Not idle");
      starts=0; edges=0; samples=0; strobes=0;
      pins='x; captured='x; reply='x;
      active=1; tx=word[7:0]; valid=1;
      @(negedge clk);
      valid=0;
      wait(ready===1);
      repeat(2) @(negedge clk);
      #1;
      active=0;
      if (starts!=1 || edges!=16 || samples!=8 || strobes!=1 || sclk!==IDLE ||
          last_ns!=strobe_ns || captured!==tx || rx_valid!==0) $fatal(1,"Invalid frame");
      $display("BYTE mode=%0d tx=%02h accept=%0d edge1=%0d pins=%016b sample1=%0d bits=%08b last=%0d dv=%0d rx=%02h",
               MODE,tx,accept_ns,first_ns,pins,sample_ns,captured,last_ns,strobe_ns,reply);
    end
    done=1;
  end
endmodule
module byte_scope;
  wire [3:0] done;
  for (genvar m=0;m<4;m++) begin : all_modes
    observe_byte #(.MODE(m)) channel(done[m]);
  end
  initial begin
    wait(&done);
    $display("BYTE_END modes=4 frames=1024 edges=16384 samples=8192");
    $finish;
  end
  initial #500000 $fatal(1,"Watchdog");
endmodule
