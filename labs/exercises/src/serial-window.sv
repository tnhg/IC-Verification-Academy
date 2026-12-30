// Six digital test words. Drive on falling edges and sample on rising edges.
module experiment;
  bit sck;
  logic ws, sd;
  logic [7:0] word [0:6];
  int early_misses, late_misses;
  always #5 sck = ~sck;

  task automatic exercise(input int slot);
    logic [7:0] stream, normal, early;
    int k, pos, n;
    stream = 0;
    for (n = 0; n <= 6*slot+1; n++) begin
      @(negedge sck);
      k = n / slot;
      ws = k[0];
      // First sample of a new WS level is still owned by the previous slot.
      if (n == 0)
        sd = 0;
      else begin
        pos = (n-1) % slot;
        if (pos < 8)
          sd = word[(n-1)/slot][7-pos];
        else
          sd = 0;
      end
      @(posedge sck);
      stream = {stream[6:0],sd};
      $display("PIN slot=%0d n=%0d ws=%b sd=%b shift=%02h",slot,n,ws,sd,stream);
      if (n >= 7 && (n-7)%slot == 0)
        early = stream;
      if (n >= 8 && (n-8)%slot == 0)
        normal = stream;
      if (n >= 9 && (n-9)%slot == 0) begin
        k = (n-9)/slot;
        if (normal !== word[k]) $fatal(1,"Misframed word %0d",k);
        if (early !== word[k]) early_misses++;
        if (stream !== word[k]) late_misses++;
        $display("CHECK slot=%0d index=%0d expected=%02h early=%02h actual=%02h late=%02h signed=%0d",
                 slot,k,word[k],early,normal,stream,$signed(normal));
      end
    end
  endtask

  initial begin
    ws = 1;
    sd = 0;
    word[0] = 8'h00;
    word[1] = 8'h85;
    word[2] = 8'h52;
    word[3] = 8'hff;
    word[4] = 8'hc0;
    word[5] = 8'h01;
    word[6] = 8'h00; // Guard for the intentionally late observation.
    exercise(8);
    // Drive a known previous WS level before starting a fresh trace.
    @(negedge sck);
    ws = 1;
    sd = 0;
    exercise(12);
    $display("RESULT words=12 correct=12 early_misses=%0d late_misses=%0d",
             early_misses,late_misses);
    $finish;
  end
endmodule
