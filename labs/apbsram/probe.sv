`timescale 1ns/1ps
// Classroom observer. APB sampled at the rising edge, internal state 1 ns later.
// Only writes via APB. Memory word 9 is observed, never initialized by the probe.
module apbsram_probe;
  bit pclk = 1, presetn = 1, psel, penable, pwrite;
  bit [7:0] paddr;
  bit [31:0] pwdata;
  wire [31:0] prdata;
  wire pready, pslverr;
  apb_top dut(.*);
  always #5 pclk = ~pclk;
  integer tick=0, access_count=0, reads=0, accepted=0, finished=0;

  task automatic step(input string phase_name, input bit wr,
                      input bit [7:0] addr, input bit [31:0] data);
    logic [31:0] pr;
    logic ready, err, started, ending;
    @(negedge pclk);
    presetn = (phase_name!="RESET");
    psel = (phase_name=="SETUP" || phase_name=="ACCESS");
    penable = (phase_name=="ACCESS");
    pwrite=wr; paddr=addr; pwdata=data;
    @(posedge pclk);
    pr=prdata; ready=pready; err=pslverr; started=dut.start; ending=dut.done;
    if (penable) access_count++;
    if (started) accepted++;
    if (ending) finished++;
    #1;
    $display("SRAM tick=%0d phase=%s wr=%b addr=%02h wdata=%08h prdata=%08h ready=%b err=%b start=%b finish=%b busy=%b done=%b sticky_err=%b en=%b mode=%b word=%03h held=%08h rdata=%08h cell=%08h",
      tick,phase_name,wr,addr,data,pr,ready,err,started,ending,dut.busy,
      dut.u_regs.done_q,dut.u_regs.err_q,dut.u_regs.en_q,dut.wr,dut.addr,
      dut.wdata,dut.rdata,dut.u_sram.mem[9]);
    if ({ready,err}!==2'b10) $fatal(1,"Unexpected APB response");
    if (penable && !wr && addr==8'h10) begin
      reads++;
      if (pr!==32'h12345678) begin
        $display("RDATA_MISMATCH tick=%0d read=%0d expected=12345678 actual=%08h",tick,reads,pr);
        $fatal(1,"Read changed memory");
      end
    end
    tick++;
  endtask

  task automatic xfer(input bit wr, input bit [7:0] addr, input bit [31:0] data);
    step("SETUP",wr,addr,data);
    step("ACCESS",wr,addr,data);
  endtask

  initial begin
    step("RESET",0,0,0);
    xfer(1,'h00,3);                     // previous EN=0, reject START
    xfer(0,'h04,0); xfer(1,'h04,4);     // read and clear ERR
    xfer(1,'h08,9); xfer(1,'h0c,'h12345678);
    xfer(1,'h00,7);                     // start a write
    xfer(1,'h0c,'hfeedabcd);            // WDATA ignored while busy
    step("IDLE",0,0,0);                 // first completion
    xfer(1,'h04,2); xfer(1,'h0c,'hdeadc0de);
    xfer(1,'h00,7);                     // another write
    step("IDLE",0,0,0);
    step("RESET",0,0,0);                // abort before commit, preserve SRAM
    xfer(0,'h04,0);
    xfer(1,'h00,1); xfer(1,'h08,9);
    xfer(1,'h0c,'hdeadbeef);            // unused by a correct read operation
    xfer(1,'h00,3);                     // start read #1
    step("IDLE",0,0,0);
    xfer(1,'h04,2);                     // completion wins against W1C
    xfer(0,'h10,0);                     // first read still sees the old word
    xfer(1,'h04,2);
    xfer(1,'h00,3);                     // start read #2, same word
    xfer(0,'h04,0); step("IDLE",0,0,0);
    xfer(0,'h10,0);
    $display("SRAM_END clocks=%0d apb=%0d starts=%0d completions=%0d rdata_checks=%0d",
             tick,access_count,accepted,finished,reads);
    $finish;
  end
  initial #2000 $fatal(1,"Timeout");
endmodule
