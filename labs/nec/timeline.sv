// Pin-only monitor. Launch on the falling edge, sample after NBA updates.
// Tick zero is the first BUSY rising edge. Negative ticks are setup clocks.
`timescale 1ns/1ps
module timeline;
  reg clk = 0;
  always #250 clk = ~clk;  // 2 MHz
  reg rst_n;
  reg [7:0] data;
  reg load, send;
  wire [7:0] pins, unused_out, oe;
  tt_um_matthewpoh_ir_remote dut (
    .clk(clk), .rst_n(rst_n), .ena(1'b1),
    .ui_in(data), .uio_in({6'b0,send,load}),
    .uo_out(pins), .uio_out(unused_out), .uio_oe(oe)
  );

  // An event is written only on a boundary or a teaching sample.
  // The comparison is still made on every tick. No RTL state is read.
  localparam integer LAST = 432037;
  reg [3:0] expected [0:LAST+16];
  reg [2:0] want;
  reg [1:0] prev;
  integer t, bad, first, rows;
  initial begin
    $readmemh("expected.mem", expected);
    bad=0; first=-1; rows=0; prev=0;
    for (t=-16; t<=LAST; t=t+1) begin
      rst_n = t >= -12 && (t < 432030 || t >= 432033);
      load=0; send=0; data=0;
      if      (t >=    -10 && t <     -6) begin load=1; data=8'ha5; end
      else if (t >=     -2 && t <      2) begin send=1; data=8'h3c; end
      else if (t >=   2000 && t <   2004) begin load=1; data=8'h5a; end
      else if (t >=   6000 && t <   6004) begin send=1; data=8'h81; end
      else if (t >= 215998 && t < 216002) begin send=1; data=8'h42; end
      else if (t >= 216008 && t < 216012) begin send=1; data=8'h69; end
      else if (t >= 432018 && t < 432022) begin send=1; data=8'h00; end
      @(posedge clk); #1;
      want=expected[t+16][2:0];
      if ((^{pins,unused_out,oe,expected[t+16]}) === 1'bx)
        $fatal(1,"UNKNOWN tick=%0d",t);
      if ({pins[7:3],unused_out,oe} !== 21'b0)
        $fatal(1,"UNUSED tick=%0d",t);
      if (expected[t+16][3] || pins[2:1]!=prev || (!bad && pins[2:0]!=want)) begin
        $display("TRACE tick=%0d rst_n=%b load=%b send=%b din=%02h busy=%b env=%b ir=%b wb=%b we=%b wi=%b",
                 t,rst_n,load,send,data,pins[2],pins[1],pins[0],want[2],want[1],want[0]);
        rows=rows+1;
      end
      prev=pins[2:1];
      if (pins[2:0] != want) begin
        if (!bad) first=t;
        bad=bad+1;
      end
      @(negedge clk);
    end
    $display("CHECK samples=%0d rows=%0d mismatches=%0d first=%0d",LAST+17,rows,bad,first);
    if (bad) $fatal(1,"PIN_MISMATCH first=%0d mismatches=%0d",first,bad);
    $display("TIMELINE PASS");
    $finish;
  end
endmodule
