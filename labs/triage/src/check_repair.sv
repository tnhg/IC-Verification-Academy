`timescale 1ns/1ps
module check_repair;
  logic valid, ready;
  wire accepted;
  compile_attempt fixed_gate(valid, ready, accepted);
  initial begin
    for (int k = 0; k < 4; k++) begin
      {valid, ready} = k[1:0];
      #1;
      $display("PROBE valid=%b ready=%b accepted=%b",valid,ready,accepted);
      if (accepted !== (k == 3)) $fatal(1, "unexpected acceptance");
    end
    $display("RECHECK samples=4");
    $finish;
  end
endmodule
