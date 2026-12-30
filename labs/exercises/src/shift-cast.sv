module experiment;
  logic signed [15:0] pair;
  logic [7:0] first, second;
  logic signed [7:0] sample;
  initial begin
    pair = 16'h5285;
    sample = pair[7:0];
    first  = pair[7:0] >>> 1;
    second = $signed(pair[7:0]) >>> 1;
    $display("SAMPLE low=%02h signed=%0d half=%0d",sample,sample,sample >>> 1);
    $display("RESULT slice=%02h cast_before=%02h cast_after=%02h",
             first,second,$signed(pair[7:0] >>> 1));
    $finish;
  end
endmodule
