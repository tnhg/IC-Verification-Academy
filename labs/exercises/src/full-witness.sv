// Two entries, no reads. Check only the FIRST blocked write of each path.
module experiment;
  bit clk, rst_n, wr;
  bit [1:0] used, bad;
  int n, limit, mask, first, good_hits, bad_fails;
  int witnessed[5], pending[5], checked[5];
  wire trigger = wr && used == 2 && first == 0;
  always #5 clk = !clk;

  // The mutation ignores full. Before the first blocked write both agree.
  always @(posedge clk) begin
    if (!rst_n) begin
      used <= 0;
      bad <= 0;
      first <= 0;
    end else begin
      if (trigger) first <= n;
      if (wr && used < 2) used <= used + 1;
      if (wr) bad <= bad + 1;
    end
  end

  ap_keep: assert property (@(posedge clk) disable iff (!rst_n)
                            trigger |=> $stable(used))
    good_hits++;
  else $fatal(1,"correct counter changed");

  ap_control: assert property (@(posedge clk) disable iff (!rst_n)
                               trigger |=> $stable(bad))
    $fatal(1,"mutation escaped");
  else begin
    bad_fails++;
    $display("CAUGHT bits=%04b n=%0d used=%0d bad=%0d",mask[3:0],n,used,bad);
  end

  initial begin
    for (limit=2; limit<=4; limit++) begin
      for (mask=0; mask<(1<<limit); mask++) begin
        // Reset is outside the limit. Sample exactly 'limit' active edges.
        rst_n = 0;
        wr = 0;
        @(negedge clk);
        rst_n = 1;
        for (n=1; n<=limit; n++) begin
          wr = mask[limit-n];  // oldest bit first
          @(negedge clk);
        end
        // Snapshot the prefix before reset can cancel an open attempt.
        if (first != 0) begin
          witnessed[limit]++;
          if (first == limit) pending[limit]++;
          else checked[limit]++;
          if (limit == 3)
            $display("WITNESS depth=3 bits=%03b first=%0d pending=%0d",
                     mask[2:0],first,first==limit);
          else
            $display("WITNESS depth=%0d bits=%04b first=%0d pending=%0d",
                     limit,mask[3:0],first,first==limit);
        end
      end
      $display("BOUND depth=%0d paths=%0d seen=%0d pending=%0d checked=%0d",
               limit,1<<limit,witnessed[limit],pending[limit],checked[limit]);
    end
    if (checked[4]!=good_hits || good_hits!=2 || bad_fails!=2)
      $fatal(1,"expected two completed pairs");
    $display("RESULT seen=%0d,%0d,%0d pending=%0d,%0d,%0d good=%0d caught=%0d",
             witnessed[2],witnessed[3],witnessed[4],
             pending[2],pending[3],pending[4],good_hits,bad_fails);
    $finish;
  end
  initial #1500 $fatal(1,"timeout");
endmodule
