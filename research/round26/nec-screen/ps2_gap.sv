// Compare two input-idle durations against the decoder's own description.
// Example: iverilog -g2012 -s gap -o gap.vvp src/*.v ps2_gap.sv && vvp gap.vvp
`timescale 1ns/1ps
module gap;
  reg clk=0, rst_n=0, ps_clk=1, ps_data=1;
  always #20 clk=~clk;
  wire [7:0] out;
  wire [7:0] data,oe;
  tt_um_benpayne_ps2_decoder dut({6'b0,ps_data,ps_clk},out,8'b0,data,oe,1'b1,clk,rst_n);
  integer tick=0, count=0, last=0;
  always @(posedge clk) begin
    #1; tick=tick+1;
    if (rst_n && out[0]===1'b1) begin
      count=count+1;
      $display("VALID number=%0d ns_since_latest_stop_rise=%0d", count,40*(tick-last));
    end
  end
  task automatic frame(input [7:0] b);
    reg [10:0] f; integer j;
    begin
      f={1'b1,~^b,b,1'b0};
      for(j=0;j<11;j=j+1)begin
        ps_data=f[j]; ps_clk=1; repeat(1250)@(negedge clk);
        ps_clk=0; repeat(1250)@(negedge clk);
      end
      ps_clk=1; last=tick;
    end
  endtask
  task automatic probe(input integer pause);
    begin
      rst_n=0; repeat(10)@(negedge clk);
      count=0;rst_n=1; repeat(500)@(negedge clk);
      frame(8'hf0); repeat(pause)@(negedge clk);
      frame(8'h15); repeat(4000)@(negedge clk);
      $display("HIGH_NS=%0d VALID_COUNT=%0d",(pause+1250)*40,count);
    end
  endtask
  initial begin
    probe(2500); probe(625);
    $finish;
  end
endmodule

