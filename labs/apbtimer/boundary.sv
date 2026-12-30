`timescale 1ns/1ps
// Bus-visible checks independent of internal registers or APB signals.
module boundary;
  localparam [31:0] LOAD=32'h40001000, COUNT=LOAD+4, CTRL=LOAD+8, STATUS=LOAD+12;
  reg clk=0, resetn=0;
  always #5 clk=~clk;
  reg [31:0] awaddr=0, wdata=0, araddr=0, gpio_in=0;
  reg [2:0] awprot=0, arprot=0;
  reg [3:0] wstrb=0;
  reg awvalid=0, wvalid=0, arvalid=0, bready=1, rready=1;
  wire awready,wready,arready,bvalid,rvalid,irq;
  wire [1:0] bresp,rresp;
  wire [31:0] rdata,gpio_out,gpio_oe;
  soc_top dut (.*);

  task automatic reset_timer;
    begin
      @(negedge clk); resetn=0;
      @(negedge clk);
      if ({irq,bvalid,rvalid} !== 0) $fatal(1,"reset");
      resetn=1;
    end
  endtask

  // Returns at the first falling edge with BVALID, half a clock after update.
  task automatic write_reg(input [31:0] address,value,input [3:0] lanes,input [1:0] code);
    begin
      @(negedge clk);
      awaddr=address; wdata=value; wstrb=lanes; awvalid=1; wvalid=1;
      @(posedge clk);
      if ({awready,wready} !== 2'b11) $fatal(1,"write acceptance");
      @(negedge clk); awvalid=0; wvalid=0;
      repeat (3) @(negedge clk);
      if (bvalid !== 1 || bresp !== code)
        $fatal(1,"write addr=%h valid=%b response=%b",address,bvalid,bresp);
    end
  endtask

  task automatic read_reg(input [31:0] address,value,input integer stall);
    begin
      @(negedge clk);
      araddr=address; arvalid=1; rready=0;
      @(posedge clk);
      if (arready !== 1) $fatal(1,"read acceptance");
      @(negedge clk); arvalid=0;
      repeat (3) @(negedge clk);
      repeat(stall+1) begin
        if (rvalid !== 1 || rresp !== 0 || rdata !== value)
          $fatal(1,"read addr=%h expected=%h got=%h valid=%b response=%b",address,value,rdata,rvalid,rresp);
        @(negedge clk);
      end
      rready=1;
    end
  endtask

  integer mode, period, elapsed, delay, tests=0;
  initial begin
    if ($test$plusargs("lanes")) begin
      reset_timer();
      write_reg(LOAD,32'h11223344,15,0);
      write_reg(LOAD,32'haabbccdd,5,0);
      read_reg(LOAD,32'h11bb33dd,0);
      write_reg(LOAD,0,0,0);
      read_reg(LOAD,32'h11bb33dd,0);
      write_reg(COUNT,32'h12345678,15,2);
      read_reg(COUNT,0,0);
      write_reg(CTRL,7,2,0);
      read_reg(CTRL,0,0);
      write_reg(LOAD,1,15,0);
      write_reg(CTRL,1,1,0);
      @(negedge clk);
      if (irq !== 0) $fatal(1,"IRQ must be masked");
      read_reg(STATUS,1,0);
      write_reg(CTRL,4,1,0);
      if (irq !== 1) $fatal(1,"pending IRQ lost on unmask");
      write_reg(STATUS,1,2,0);
      write_reg(STATUS,0,1,0);
      if (irq !== 1) $fatal(1,"bad W1C");
      write_reg(STATUS,1,1,0);
      if (irq !== 0) $fatal(1,"pending IRQ not cleared");
      read_reg(STATUS,0,0);
      $display("LANES PASS merged=11bb33dd count_write=SLVERR pending_masked=1 clear=1");
    end else if ($test$plusargs("sweep")) begin
      for (mode=0; mode<=1; mode=mode+1) begin
        for (period=0; period<=17; period=period+1) begin
          reset_timer();
          write_reg(LOAD,period,15,0);
          write_reg(CTRL,5+(mode*2),1,0);
          if (irq !== 0) $fatal(1,"IRQ on start");
          delay = (period==0) ? 1 : period;
          for (elapsed=1; elapsed<=delay+1; elapsed=elapsed+1) begin
            @(negedge clk);
            if (irq !== (elapsed>=delay)) $fatal(1,"IRQ latency period=%0d mode=%0d",period,mode);
          end
          read_reg(CTRL,mode ? 7 : 4,0);
          read_reg(STATUS,1,0);
          tests=tests+1;
        end
      end
      $display("SWEEP PASS modes=2 reload=0..17 cases=%0d", tests);
    end else if ($test$plusargs("snapshot")) begin
      reset_timer();
      write_reg(LOAD,12,15,0);
      write_reg(CTRL,5,1,0);
      // Read captured at the 5th edge after start, before that edge decrements.
      // Keep the response blocked across the actual expiry.
      read_reg(COUNT,8,10);
      if (irq !== 1) $fatal(1,"timer froze under R backpressure");
      read_reg(COUNT,0,0);
      read_reg(STATUS,1,0);
      $display("SNAPSHOT PASS sample=8 extra_stall=10 live_after=0 pending=1");
    end else $fatal(1,"unknown boundary test");
    $finish;
  end
  initial #100000 $fatal(1,"boundary timeout");
endmodule
