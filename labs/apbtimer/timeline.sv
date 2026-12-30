// Trace AXI -> APB -> timer. The bus is sampled before the rising edge,
// the timer a nanosecond after it so registered updates are visible.
`timescale 1ns/1ps
module timeline;
  localparam [31:0] TIMER = 32'h40001000;
  reg clk=0, resetn=0;
  always #5 clk = ~clk;
  reg [31:0] awaddr=0, wdata=0, araddr=0, gpio_in=0;
  reg [2:0] awprot=0, arprot=0;
  reg [3:0] wstrb=0;
  reg awvalid=0, wvalid=0, arvalid=0, bready=1, rready=1;
  wire awready, wready, arready, bvalid, rvalid, irq;
  wire [1:0] bresp, rresp;
  wire [31:0] rdata, gpio_out, gpio_oe;
  soc_top dut (.*);

  integer tick, saved_reload, saved_count;
  reg saved_run, saved_pending, saved_irq;
  reg [31:0] prior_addr=0, prior_data=0;
  reg [3:0] prior_strb=0;
  reg [31:0] expected_count=0, expected_reload=0;
  reg expected_run=0, expected_pending=0;

  task automatic offer(input [31:0] offset, value, input [3:0] mask);
    begin
      awvalid = 1;
      wvalid = 1;
      awaddr = TIMER + offset;
      wdata = value;
      wstrb = mask;
      prior_addr = awaddr;
      prior_data = wdata;
      prior_strb = mask;
    end
  endtask

  initial begin
    repeat (2) @(posedge clk);
    for (tick = 0; tick <= 30; tick = tick + 1) begin
      @(negedge clk);
      resetn = (tick != 0);
      awvalid = 0; wvalid = 0; awaddr = 0; wdata = 0; wstrb = 0;
      case (tick)
         1: offer(0, 8, 15);
         6: offer(8, 7, 1);
        11: offer(0, 5, 15);
        19: offer(12, 1, 1);
        25: offer(12, 1, 1);
      endcase

      @(posedge clk);
      if (awvalid && {awready,wready} !== 2'b11) $fatal(1,"AXI slots busy");
      if (dut.psel !== (tick==3 || tick==4 || tick==8 || tick==9 || tick==13 ||
                        tick==14 || tick==21 || tick==22 || tick==27 || tick==28))
        $fatal(1,"APB selection at tick %0d", tick);
      if (dut.penable !== (tick==4 || tick==9 || tick==14 || tick==22 || tick==28) ||
          dut.commit !== dut.penable || dut.pready !== 1 || dut.pslverr !== 0)
        $fatal(1,"APB phase at tick %0d", tick);
      if (dut.psel && {dut.pwrite,dut.paddr,dut.pwdata,dut.pstrb} !==
                      {1'b1,prior_addr,prior_data,prior_strb}) $fatal(1,"APB payload");
      if (bvalid !== (tick==5 || tick==10 || tick==15 || tick==23 || tick==29) ||
          (bvalid && bresp !== 0) || rvalid !== 0) $fatal(1,"AXI response");
      saved_reload = dut.reload;
      saved_count = dut.count;
      saved_run = dut.running;
      saved_pending = dut.pending;
      saved_irq = irq;
      $write("TRACE tick=%0d resetn=%0b aw=%0b w=%0b b=%0b axaddr=%08x axdata=%08x axstrb=%x ",
             tick, resetn, awvalid && awready, wvalid && wready, bvalid && bready, awaddr, wdata, wstrb);
      $write("sel=%0b en=%0b ready=%0b wr=%0b addr=%08x data=%08x strb=%x commit=%0b ",
             dut.psel, dut.penable, dut.pready, dut.psel && dut.pwrite, dut.psel ? dut.paddr : 0,
             dut.psel ? dut.pwdata : 0, dut.psel ? dut.pstrb : 4'b0, dut.commit);
      #1;
      $display("reload=%0d->%0d count=%0d->%0d run=%0b->%0b pending=%0b->%0b irq=%0b->%0b",
               saved_reload,dut.reload,saved_count,dut.count,saved_run,dut.running,
               saved_pending,dut.pending,saved_irq,irq);

      // Absolute deadlines, independent of the DUT's decrement and reload logic.
      if (tick == 4) expected_reload = 8;
      if (tick == 9) expected_run = 1;
      if (tick == 14) expected_reload = 5;
      if (tick >= 9) expected_count = (tick < 17) ? (17-tick) : 5-((tick-17)%5);
      expected_pending = (tick >= 17 && tick < 28);
      if (dut.count !== expected_count)
        $fatal(1,"COUNT_MISMATCH tick=%0d expected=%0d got=%0d", tick,expected_count,dut.count);
      if ({dut.reload,dut.running,dut.pending,irq} !==
          {expected_reload,expected_run,expected_pending,expected_pending})
        $fatal(1,"Timer status at tick %0d",tick);
    end
    $display("TIMELINE PASS ticks=31 writes=5 expiry=17,22,27 simultaneous_clear=22 cleared=28");
    $finish;
  end
  initial #1000 $fatal(1,"timeline timeout");
endmodule
