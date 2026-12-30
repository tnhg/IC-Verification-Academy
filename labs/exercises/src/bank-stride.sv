// Each bit in a mask identifies a bank selected by at least one client.
module experiment;
  bit [3:0] linear, swizzled;
  bit [7:0] addr;
  int l4, x4;
  initial begin
    for (int step=4; step<=5; step++) begin
      linear = '0;
      swizzled = '0;
      for (int i=0; i<4; i++) begin
        addr = step*i;
        linear[addr[1:0]] = 1;
        swizzled[addr[1:0] ^ addr[3:2]] = 1;
        $display("BANK step=%0d addr=%0d lin=%0d xor_id=%0d",
                 step,addr,addr[1:0],addr[1:0] ^ addr[3:2]);
      end
      if (step == 4) begin
        l4 = $countones(linear);
        x4 = $countones(swizzled);
      end
    end
    $display("RESULT linear4=%0d xor4=%0d linear5=%0d xor5=%0d",
             l4,x4,$countones(linear),$countones(swizzled));
    $finish;
  end
endmodule
