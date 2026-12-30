module experiment;
  logic [7:0] a, b, narrow;
  logic [8:0] wide, widened_late;

  initial begin
    a = 8'd250;
    b = 8'd12;
    narrow = a + b;
    wide = {1'b0, a} + {1'b0, b};
    widened_late = {1'b0, narrow};
    $display("RESULT narrow=%0d wide=%0d late=%0d",
             narrow, wide, widened_late);
    $finish;
  end
endmodule
