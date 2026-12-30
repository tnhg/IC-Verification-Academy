`timescale 1ns/1ps
// One reference byte per address, no use of the UVM classes or the DUT array
// in the oracle. The mem[0] tap is displayed for diagnosis only.
module probe;
  logic clk=0, rst_n, req, we, rvalid;
  logic [3:0] addr;
  logic [7:0] wdata, rdata;
  sync_memory dut(.*);
  always #5ns clk = !clk;

  bit trace;
  bit [15:0] known;
  logic [7:0] image [0:15];
  logic [7:0] expected;
  integer tick=0, mismatches=0, cases=0;
  integer hits[0:7];

  task automatic cycle(input logic [2:0] ctrl, input logic [3:0] a, input logic [7:0] d);
    logic ev;
    if (tick) @(negedge clk);
    {rst_n,req,we} = ctrl;
    addr = a;
    wdata = d;
    @(posedge clk);
    ev = (ctrl == 3'b110);
    if (!rst_n) expected = 0;
    else if (ev) begin
      if (!known[a]) $fatal(1,"read before initialization tick=%0d",tick);
      expected = image[a];
    end else if (req) begin
      image[a] = d;
      known[a] = 1;
    end
    #1ps;
    if (trace)
      $display("TRACE tick=%0d ps=%0d rst_n=%b req=%b we=%b addr=%h wdata=%h valid=%b data=%h exp_valid=%b exp_data=%h cell0=%h model0=%h",
               tick,$rtoi($realtime*1000.0+0.5),rst_n,req,we,addr,wdata,rvalid,rdata,ev,expected,dut.mem[0],image[0]);
    if (rvalid !== ev) $fatal(1,"RVALID tick=%0d expected=%b got=%b",tick,ev,rvalid);
    if (rdata !== expected) begin
      if (ev) $display("MISMATCH RDATA tick=%0d expected=%h got=%h",tick,expected,rdata);
      else $display("MISMATCH HOLD_OR_RESET tick=%0d expected=%h got=%h",tick,expected,rdata);
      mismatches++;
      // Look at exactly one following beat after a bad read, like the UVM monitor.
      if (!trace || !ev || mismatches>1) $fatal(1,"RESPONSE tick=%0d errors=%0d",tick,mismatches);
    end
    tick++;
  endtask

  initial begin
    trace = $test$plusargs("trace");
    cycle(3'b000,0,0);
    if (trace) begin
      cycle(3'b111,0,8'h58);
      cycle(3'b101,0,8'h58);
      cycle(3'b110,0,0);
      cycle(3'b111,15,8'hc3);
      cycle(3'b110,15,0);
      cycle(3'b000,15,0);
      cycle(3'b011,0,8'ha7);
      cycle(3'b101,0,8'ha7);
      cycle(3'b110,0,0);
      cycle(3'b100,0,0);
      cycle(3'b110,15,0);
      if (tick!=12 || mismatches) $fatal(1,"trace failed");
      $display("TIMELINE PASS cycles=%0d",tick);
    end else begin
      // For every legal binary input vector, set all locations to unique
      // preconditions different from the attempted write. Read back all 16.
      for (int c=0; c<8; c++) begin
        hits[c]=0;
        for (int a=0; a<16; a++) begin
          for (int d=0; d<256; d++) begin
            for (int j=0; j<16; j++) cycle(3'b111,j[3:0],8'(d+j+1));
            cycle(c[2:0],a[3:0],d[7:0]);
            for (int j=0; j<16; j++) cycle(3'b110,j[3:0],0);
            cases++;
            hits[c]++;
          end
        end
        if (hits[c]!=4096) $fatal(1,"missing cross");
        $display("CROSS rst_n_req_we=%03b address_data=%0d",c[2:0],hits[c]);
      end
      if (cases!=32768 || tick!=1081345 || mismatches) $fatal(1,"short sweep");
      $display("SWEEP PASS vectors=%0d cycles=%0d readbacks=%0d",cases,tick,cases*16);
    end
    $finish;
  end
endmodule
