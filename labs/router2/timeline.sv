// Each lane carries one 16-bit packet. Channel 0 occupies the low bits.
// Drive at falling edges, inspect the settled buses before the rising edge.
module timeline;
  bit clk, rst=1;
  bit [1:0] in_valid, in_dest, out_ready;
  bit [31:0] in_data;
  logic [1:0] in_ready, out_valid, out_src;
  logic [31:0] out_data;
  packet_router dut (.*);
  initial forever #5 clk = ~clk;

  int tick=0;
  int accepts=0;
  int delivers=0;
  bit [1:0] held, blocked;
  bit [1:0] last_src, last_dest;
  bit [31:0] last_out, last_in;
  bit b1_pending;

  task automatic step(input bit [1:0] iv, dest,
                      input bit [15:0] i0, i1, input bit [1:0] ready);
    bit [1:0] take, send;
    @(negedge clk);
    rst = tick == 0;
    in_valid = iv;
    in_dest = dest;
    in_data = {i1,i0};
    out_ready = ready;
    #1;
    take = in_valid & in_ready;
    send = out_valid & out_ready;
    $display("TRACE tick=%0d rst=%b iv=%02b ir=%02b dest=%02b i0=%04x i1=%04x ov=%02b or=%02b src=%02b o0=%04x o1=%04x take=%02b send=%02b",
      tick, rst, in_valid, in_ready, in_dest, i0, i1, out_valid, out_ready, out_src & out_valid,
      out_valid[0] ? out_data[15:0] : 16'b0, out_valid[1] ? out_data[31:16] : 16'b0, take, send);
    for (int p=0; p<2; p++) begin
      if (blocked[p] && (!in_valid[p] || in_dest[p] != last_dest[p] ||
                         in_data[p*16+:16] != last_in[p*16+:16]))
        $fatal(1,"Source withdrew packet tick=%0d port=%0d",tick,p);
      if (held[p] && (!out_valid[p] || out_src[p] != last_src[p] ||
                      out_data[p*16+:16] != last_out[p*16+:16]))
        $fatal(1,"HOLD_BROKEN tick=%0d out=%0d expected=%04x got=%04x",
               tick,p,last_out[p*16+:16],out_data[p*16+:16]);
      if (take[p]) accepts++;
      if (send[p]) delivers++;
    end
    held=out_valid & ~out_ready;
    blocked=in_valid & ~in_ready;
    last_out=out_data;
    last_in=in_data;
    last_src=out_src;
    last_dest=in_dest;
    @(posedge clk);
    #1;
    tick++;
  endtask

  initial begin
    // iv, destination mask, source 0 word, source 1 word, output readiness
    step(0,0,0,0,3);
    step(3,0,'ha001,'hb001,3);
    step(3,1,'ha002,'hb001,0);
    step(2,0,0,'hb001,2);
    b1_pending=blocked[1];  // Honor any handshake, even on a faulty DUT.
    step(b1_pending ? 3 : 1,1,'ha003,b1_pending ? 'hb001 : 0,0);
    step(2,0,0,'hb001,1);
    step(3,2,'ha004,'hb002,3);
    step(3,2,'ha005,'hb003,0);
    step(3,2,'ha005,'hb003,2);
    step(1,0,'ha005,0,1);
    step(0,0,0,0,3);
    step(0,0,0,0,3);
    if (out_valid != 0 || accepts != 8 || delivers != 8)
      $fatal(1,"Timeline did not drain");
    $display("TIMELINE PASS ticks=%0d accepted=%0d delivered=%0d",tick,accepts,delivers);
    $finish;
  end
  initial #500 $fatal(1,"Timeline timeout");
endmodule
