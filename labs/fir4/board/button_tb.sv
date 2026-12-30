// Deterministic classroom probe. A digital simulation cannot show metastability.
`timescale 1ns/1ps
module button_tb;
  reg clk=0, btnC=0;
  wire [15:0] led;
  basys3_top #(.ROM_FILE("fpga/vectors/golden4096.hex")) dut(clk,btnC,led);
  always #5 clk=~clk;
  integer revised, accepted=0, checked=0, x, h1=0, h2=0, h3=0, weight=0;
  reg signed [33:0] want;
  reg signed [15:0] quant;
  // Recompute each weighted sum directly from the samples accepted by the FIR.
  // This wrapper allows at most one input in flight.
  always @(posedge clk) begin
    if (dut.rst) begin
      h1=0; h2=0; h3=0;
      accepted=0; checked=0; weight=0;
    end else begin
      if (dut.test.vin && dut.test.rin) begin
        if (accepted!=checked) $fatal(1,"more than one outstanding");
        x=$signed(dut.test.sample);
        if (accepted==0 && x!=16384) $fatal(1,"did not start with the impulse");
        weight=x+3*h1+3*h2+h3;
        h3=h2; h2=h1; h1=x;
        accepted=accepted+1;
      end
      if (dut.test.vout && dut.test.rout) begin
        if (accepted!=checked+1) $fatal(1,"unexpected retirement");
        want=weight*4096;
        quant=weight>>>3;
        if (dut.test.raw!==want || dut.test.y!==quant) $fatal(1,"bad arithmetic at %0d",checked);
        checked=checked+1;
      end
    end
  end
  task automatic finish_run(input integer idx);
    begin
      wait (dut.rst===0);
      wait (dut.done===1);
      #0.5;
      if ({led[15:12],led[10:0]}!==15'h4100 || dut.retired!==4096 ||
          checked!=4096 || accepted!=4096) $fatal(1,"status or counts");
      $display("BIST run=%0d accepted=%0d checked=%0d retired=%0d pass=%b fail=%b timeout=%b",
          idx,accepted,checked,dut.retired,led[15],led[9],led[10]);
    end
  endtask
  task automatic hold_press(input integer idx, input integer offset);
    integer k, orig, first;
    begin
      // Entry is a falling edge. Assert with a known offset after the next rising edge.
      @(posedge clk); #0.1;
      orig=dut.retired;
      #(offset-0.1);
      btnC=1; #0.1;
      if (dut.rst!==!revised) $fatal(1,"unexpected asynchronous assertion");
      first=0;
      for(k=1;k<=4;k=k+1) begin
        @(posedge clk); #0.1;
        if (dut.rst!==((!revised)||(k>=2))) $fatal(1,"incorrect sampled reset");
        if (dut.rst && dut.retired===0 && dut.done===0 && dut.fail===0 && first==0) first=k;
        if (k>=3 && (dut.retired!==0 || accepted!=0 || checked!=0 ||
             {led[15:12],led[10:0]}!==0 || dut.test.phase!==0 ||
             dut.test.dut.v1!==0 || dut.test.dut.v2!==0)) $fatal(1,"stale state after button");
      end
      if(first!=(revised?3:1)) $fatal(1,"wrong BIST clear edge");
      $display("PRESS run=%0d offset_ns=%0d previous=%0d first_clear_edge=%0d",idx,offset,orig,first);
      @(negedge clk); btnC=0;
      @(posedge clk); #0.1; if(dut.rst!==1) $fatal(1,"early release");
      @(posedge clk); #0.1; if(dut.rst!==0) $fatal(1,"late release");
    end
  endtask
  task automatic interrupt_at(input integer target, input integer phase, input integer idx, input integer offset);
    begin
      // Launch from the preceding edge. Check the actual interrupted phase in the trace.
      while (dut.retired!==target || dut.test.phase!==phase) @(negedge clk);
      $display("INTERRUPT run=%0d retired=%0d phase_before_edge=%0d",idx,dut.retired,dut.test.phase);
      hold_press(idx,offset);
    end
  endtask
  reg [34:0] saved;
  initial begin
    if (!$value$plusargs("revision=%d",revised)) $fatal(1,"variant");
    finish_run(0);
    @(negedge clk); hold_press(1,1);
    interrupt_at(37,0,2,3);
    interrupt_at(1023,1,3,7);
    interrupt_at(3071,2,4,9);
    interrupt_at(4096,3,5,1);
    finish_run(5);
    // Deliberately corrupt only the reference field. Actual FIR arithmetic must still match.
    saved=dut.test.rom[60];
    dut.test.rom[60][0]=~dut.test.rom[60][0];
    @(negedge clk); hold_press(6,3);
    wait (dut.done===1); #0.5;
    if (dut.retired!==60 || checked!=61 || led[15]!==0 || led[9]!==1 || led[10]!==0)
      $fatal(1,"reference fault escaped");
    repeat(4) begin @(negedge clk); if (!dut.fail || !dut.done) $fatal(1,"not sticky"); end
    $display("BAD_REFERENCE index=60 checked=%0d retired=%0d fail=%b timeout=%b",checked,dut.retired,led[9],led[10]);
    dut.test.rom[60]=saved;
    hold_press(7,7);
    finish_run(7);
    // The 3 ns pulse is strictly between rising clock edges. It must be missed by the synchronizer.
    @(posedge clk); #2; btnC=1; #3; btnC=0;
    @(posedge clk); #0.1;
    if (dut.done!==revised || dut.rst!==!revised) $fatal(1,"pulse capture differs");
    $display("SHORT_PULSE duration_ns=3 captured=%b done=%b",dut.rst,dut.done);
    if (!revised) finish_run(8);
    $display("PASS button_tb revision=%0d",revised);
    $finish;
  end
  initial begin
    #2000000; $fatal(1,"timeout");
  end
endmodule
