module experiment;
  logic [7:0] mirror, cmd, once, twice;
  int accepted, published;

  task automatic observe(input logic [7:0] data);
    published++;
    mirror ^= data;
    $display("PRED count=%0d value=%02h", published, mirror);
  endtask

  initial begin
    accepted = 0;
    published = 0;
    mirror = 8'ha6;
    cmd = 8'h13;
    accepted++;
    observe(cmd);
    once = mirror;
    observe(cmd);  // the monitor publishes the same acceptance again
    twice = mirror;
    if (once !== 8'hb5 || twice !== 8'ha6 || published != accepted+1)
      $fatal(1, "unexpected prediction");
    $display("RESULT once=%02h twice=%02h accepted=%0d published=%0d",
             once, twice, accepted, published);
    $finish;
  end
endmodule
