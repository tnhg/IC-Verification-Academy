module experiment;
  logic [15:0] balance, coin, wrapped, credited;
  logic [16:0] full;
  integer gap;
  initial begin
    coin = 16'd50;
    for (int b=0; b<=65535; b++) begin
      balance = b[15:0];
      wrapped = balance + coin;
      credited = (wrapped < balance) ? 16'hffff : wrapped;
      full = {1'b0,balance} + {1'b0,coin};
      gap = full - credited;
      if (full !== b+50 || credited !== (b+50 > 65535 ? 65535 : b+50))
        $fatal(1, "balance=%0d credited=%0d", b, credited);
      if (b==65485 || b==65486 || b==65500 || b==65535)
        $display("ADD old=%0d full=%0d wrapped=%0d credited=%0d gap=%0d",
                 balance, full, wrapped, credited, gap);
      if (b==65500)
        $display("RESULT full=%0d wrapped=%0d credited=%0d change=%0d gap=%0d",
                 full, wrapped, credited, credited-16'd50, gap);
    end
    $finish;
  end
endmodule
