module experiment;
  logic [19:0] digits;
  logic [3:0] digit;
  int weight, value;
  initial begin
    digits = 20'h65485;
    weight = 1;
    value = 0;
    for (int pos=0; pos<5; pos++) begin
      digit = digits[4*pos +: 4];
      if ($isunknown(digit) || digit > 9) $fatal(1,"bad BCD digit");
      value += digit * weight;
      $display("DIGIT pos=%0d digit=%0d weight=%0d sum=%0d",
                pos, digit, weight, value);
      weight *= 10;
    end
    if (value != 1309*50 + 3*10 + 1*5) $fatal(1,"wrong change");
    $display("RESULT bcd=%05h raw=%0d value=%0d",digits,digits,value);
    $finish;
  end
endmodule
