class packet;
  int data;
endclass

module experiment;
  packet a, b, saved_a, saved_b;

  task automatic replace_both(inout packet x, ref packet y);
    x.data = 8;
    y.data = 8;
    x = new;
    y = new;
    x.data = 12;
    y.data = 12;
    #2;
  endtask

  initial begin
    a = new;
    b = new;
    a.data = 3;
    b.data = 3;
    saved_a = a;
    saved_b = b;
    fork
      replace_both(a,b);
      begin
        #1;
        $display("DURING a=%0d b=%0d", a.data, b.data);
      end
    join
    $display("RESULT a=%0d b=%0d saved_a=%0d saved_b=%0d",
             a.data, b.data, saved_a.data, saved_b.data);
    $finish;
  end
endmodule
