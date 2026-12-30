// Synchronous reset. Each row is stable from one falling edge to the next.
module experiment;
  bit clk, rst_n, wr, past_valid;
  bit [1:0] used;
  wire blocked = (used == 2 && wr);
  int n, raw_hit, raw_fail, guarded_hit, guarded_fail;
  always #5 clk = !clk;

  always @(posedge clk) begin
    $display("HIST n=%0d rst_n=%0d wr=%0d used=%0d blocked=%0d past_valid=%0d",
             n,rst_n,wr,used,blocked,past_valid);
    if (!rst_n) begin
      used <= 0;
      past_valid <= 0;
    end else begin
      if (wr && used < 2) used <= used + 1;
      past_valid <= 1;
    end
  end

  ap_raw: assert property (@(posedge clk) disable iff (!rst_n)
                           $past(blocked) |-> $stable(used))
    raw_hit++;
  else begin
    raw_fail++;
    $display("RAW_FAIL n=%0d used=%0d",n,used);
  end

  ap_guarded: assert property (@(posedge clk) disable iff (!rst_n)
                               past_valid && $past(blocked) |-> $stable(used))
    guarded_hit++;
  else guarded_fail++;

  task automatic step(bit reset_level, write_enable);
    n++;
    rst_n = reset_level;
    wr = write_enable;
    @(negedge clk);
  endtask

  initial begin
    step(0,0);
    step(1,1);
    step(1,1);
    step(0,1);  // full before this edge, but reset has priority
    step(1,1);
    step(1,1);
    step(1,1);  // genuine blocked write
    step(1,0);
    if (raw_hit!=1 || raw_fail!=1 || guarded_hit!=1 || guarded_fail!=0)
      $fatal(1,"history qualification changed");
    $display("RESULT raw_hit=%0d raw_fail=%0d guarded_hit=%0d guarded_fail=%0d",
             raw_hit,raw_fail,guarded_hit,guarded_fail);
    $finish;
  end
  initial #100 $fatal(1,"timeout");
endmodule
