// Check the settled signals on every edge, even when a transfer stalls.
// Rows contain external offers and readiness, followed by expected outputs.
module replay;
  bit clk, rst=1;
  bit [1:0] in_valid, in_dest, out_ready;
  bit [31:0] in_data;
  logic [1:0] in_ready, out_valid, out_src;
  logic [31:0] out_data;
  packet_router dut (.*);
  initial forever #5 clk = ~clk;

  string name;
  int fd, steps, accepted=0, delivered=0, dropped=0;
  bit reset_arg;
  bit [1:0] iv_arg, dest_arg, ready_arg;
  bit [1:0] exp_ready, exp_valid, exp_src;
  bit [15:0] i0, i1, e0, e1;
  initial begin
    if (!$value$plusargs("STEPS=%d",steps) || !$value$plusargs("CASE=%s",name))
      $fatal(1,"Missing vector parameters");
    fd = $fopen({name,".vec"},"r");
    if (fd==0) $fatal(1,"Missing vector file");
    for (int t=0; t<steps; t++) begin
      @(negedge clk);
      if ($fscanf(fd,"%h %h %h %h %h %h %h %h %h %h %h\n",
          reset_arg,iv_arg,dest_arg,i0,i1,ready_arg,exp_ready,exp_valid,exp_src,e0,e1) != 11)
        $fatal(1,"Malformed vector at %0d",t);
      rst = reset_arg;
      in_valid = iv_arg;
      in_dest = dest_arg;
      out_ready = ready_arg;
      in_data = {i1,i0};
      #1;
      if (in_ready != exp_ready || out_valid != exp_valid || (out_src & out_valid) != exp_src)
        $fatal(1,"Control mismatch row=%0d ir=%02b ov=%02b src=%02b",t,in_ready,out_valid,out_src);
      if ((out_valid[0] && out_data[15:0] != e0) || (out_valid[1] && out_data[31:16] != e1))
        $fatal(1,"Payload mismatch row=%0d expected=%04x,%04x got=%08x",t,e1,e0,out_data);
      for (int p=0; p<2; p++) begin
        if (rst) begin
          if (out_valid[p]) dropped++;
        end else begin
          if (in_valid[p] && in_ready[p]) accepted++;
          if (out_valid[p] && out_ready[p]) delivered++;
        end
      end
      @(posedge clk);
    end
    #1;
    $fclose(fd);
    if (out_valid != 0 || accepted != delivered+dropped)
      $fatal(1,"Conservation check");
    $display("REPLAY PASS cycles=%0d accepted=%0d delivered=%0d discarded=%0d",steps,accepted,delivered,dropped);
    $finish;
  end
  initial #100000 $fatal(1,"Replay timeout");
endmodule
