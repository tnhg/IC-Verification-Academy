// Count the two endpoints of a packed range, even if one is negative.
module experiment;
  localparam int N = 1;
  localparam int B = $clog2(N);
  localparam int W = (N>1) ? B : 1;
  logic [B-1:0] raw;
  logic [W-1:0] guarded;
  logic [7:0] address = 8'd13;
  wire [W-1:0] bank = '0;
  wire [7:0] row = address;
  initial begin
    #1ns;
    $display("RANGE left=%0d right=%0d", $left(raw), $right(raw));
    $display("RESULT B=%0d raw=%0d guarded=%0d bank=%0d row=%0d",
             B,$bits(raw),$bits(guarded),bank,row);
    $finish;
  end
endmodule
