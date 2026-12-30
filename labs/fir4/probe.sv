`timescale 1ns/1ps
// The file contains decisions of a queue model, independent of all internal RTL.
module probe;
  reg clk=0, rst=1, iv=0, ordy=0;
  reg signed [15:0] x=0;
  wire ir, ov;
  wire signed [15:0] y;
  wire signed [33:0] raw;
  fir4_pipeline dut(clk,rst,iv,ir,x,ov,ordy,y,raw);
  always #5 clk=~clk;

  integer fd,n,t=0, rows,show;
  integer reset, offer, sample, drain, can_push, has_item, weighted;
  integer pushes=0,pops=0,blocked=0,held=0,bad=0,first=-1;
  reg signed [33:0] expect_raw;
  reg signed [15:0] expect_y;
  initial begin
    fd=$fopen("probe.txt","r");
    if (!fd || !$value$plusargs("rows=%d",rows) || rows<1 ||
        !$value$plusargs("show=%d",show)) $fatal(1,"Invalid arguments");
    // A complete synchronous reset precedes the first numbered transaction.
    @(posedge clk);
    while(t<rows) begin
      n=$fscanf(fd,"%d %d %d %d %d %d %d\n",reset,offer,sample,drain,can_push,has_item,weighted);
      if(n!=7) $fatal(1,"Short vector file");
      @(negedge clk);
      rst=reset; iv=offer; x=sample; ordy=drain;
      expect_raw=weighted * 34'sd4096;
      expect_y=weighted >>> 3;
      @(posedge clk);
      if(t<show)
        $display("TRACE tick=%0d rst=%b iv=%b x=%0d ir=%b push=%b ov=%b ordy=%b pop=%b raw=%0d y=%0d exp_w=%0d exp_y=%0d",
          t,rst,iv,x,ir,iv&&ir,ov,ordy,ov&&ordy,raw,y,weighted,expect_y);
      if(ir!==can_push[0] || ov!==has_item[0]) $fatal(1,"Handshake tick=%0d",t);
      if(ov && (raw!==expect_raw || y!==expect_y)) begin
        if(first<0) first=t;
        bad=bad+1;
        $display("MISMATCH tick=%0d pop=%b raw=%0d expected_raw=%0d y=%0d expected_y=%0d",t,ordy,raw,expect_raw,y,expect_y);
      end
      if(iv && ir) pushes=pushes+1;
      if(ov && ordy) pops=pops+1;
      if(iv && !ir && !rst) blocked=blocked+1;
      if(ov && !ordy) held=held+1;
      #1;
      // These internal signals explain the trace. They do not drive the check.
      if(t<show)
        $display("AFTER tick=%0d z1=%0d z2=%0d z3=%0d v1=%b v2=%b",t,dut.z1,dut.z2,dut.z3,dut.v1,dut.v2);
      t=t+1;
    end
    if($fgetc(fd)!=-1 || dut.v1!==0 || dut.v2!==0) $fatal(1,"Incomplete drain");
    $fclose(fd);
    $display("PROBE rows=%0d accepted=%0d retired=%0d blocked=%0d stalled=%0d mismatches=%0d first=%0d",
             t,pushes,pops,blocked,held,bad,first);
    if(bad) $fatal(1,"Unexpected payload first=%0d mismatches=%0d",first,bad);
    $finish;
  end
endmodule
