module experiment;
  class slot #(type T = int);
    static bit filled;
    static T stored;

    static function void put(input T value);
      stored = value;
      filled = 1;
    endfunction

    static function bit get(inout T value);
      if (!filled) return 0;
      value = stored;
      return 1;
    endfunction
  endclass

  typedef slot#(int) numbers;
  typedef slot#(string) labels;

  initial begin
    int n;
    string s;
    bit ok;
    n = 0;
    s = "idle";
    slot#(int)::put(37);
    ok = numbers::get(n);
    $display("A ok=%0d n=%0d", ok, n);
    if (!ok || n != 37) $fatal(1, "alias failed");

    ok = labels::get(s);
    $display("B ok=%0d s=%s", ok, s);
    if (ok || s != "idle") $fatal(1, "bad miss");

    labels::put("go");
    ok = labels::get(s);
    n = 0;
    if (!numbers::get(n)) $fatal(1, "lost number");
    $display("C ok=%0d s=%s n=%0d", ok, s, n);
    if (!ok || s != "go" || n != 37) $fatal(1, "C check failed");
    $display("RESULT ok=%0d s=%s n=%0d", ok, s, n);
    $finish;
  end
endmodule
