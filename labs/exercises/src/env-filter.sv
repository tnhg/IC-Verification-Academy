// Four-bit histories, MSB first. Each filter acts on a separate copy of the set.
module experiment;
  int kept[4], seen[4], pending[4], caught[4];
  bit [3:0] bits, allow;
  bit [1:0] bad;
  int first;
  bit failed;

  initial begin
    for (int m=0; m<16; m++) begin
      bits = m;
      allow[0] = 1;
      allow[1] = (bits & (bits >> 1)) == 0;
      allow[2] = !bits[3];
      allow[3] = !bits[0];

      // A procedural model of the buggy counter, not a formal assume.
      bad = 0;
      first = 0;
      failed = 0;
      for (int n=1; n<=4; n++) begin
        if (first != 0 && n == first+1) failed = bad != 2;
        if (first == 0 && bits[4-n] && bad == 2) first = n;
        if (bits[4-n]) bad = bad + 1;
      end

      $display("PATH bits=%04b allow=%04b first=%0d failed=%0d",
               bits,allow,first,failed);
      for (int k=0; k<4; k++) begin
        if (allow[k]) begin
          kept[k]++;
          if (first != 0) seen[k]++;
          if (first == 4) pending[k]++;
          if (failed) caught[k]++;
        end
      end
    end
    for (int k=0; k<4; k++)
      $display("ENV k=%0d kept=%0d seen=%0d pending=%0d caught=%0d",
               k,kept[k],seen[k],pending[k],caught[k]);
    if (kept[0]!=16 || kept[1]!=8 || kept[2]!=8 || kept[3]!=8)
      $fatal(1,"unexpected filter sizes");
    $display("RESULT seen=%0d,%0d,%0d,%0d pending=%0d,%0d,%0d,%0d caught=%0d,%0d,%0d,%0d",
             seen[0],seen[1],seen[2],seen[3],pending[0],pending[1],pending[2],pending[3],
             caught[0],caught[1],caught[2],caught[3]);
    $finish;
  end
endmodule
