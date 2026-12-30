// Both active-low pulses last three enabled cycles.
module experiment;
  bit a_n, b_n;
  int low_a, low_b, diffs;
  int first = -1;
  initial begin
    for (int x=0; x<8; x++) begin
      a_n = !(x>=2 && x<5);
      b_n = !(x>=3 && x<6);
      low_a += !a_n;
      low_b += !b_n;
      if (a_n != b_n) begin
        if (first<0) first=x;
        diffs++;
      end
      $display("PIX x=%0d h=%b%b", x,a_n,b_n);
    end
    $display("RESULT low_a=%0d low_b=%0d diffs=%0d first=%0d",low_a,low_b,diffs,first);
    $finish;
  end
endmodule
