class packet;
  int data;
endclass

module experiment;
  packet a, b, old_a, old_b;

  task automatic via_input(input packet p);
    p.data = 9;
    p = new;
    p.data = 17;
    $display("INPUT local=%0d caller=%0d old=%0d", p.data, a.data, old_a.data);
  endtask

  task automatic via_ref(ref packet p);
    p.data = 9;
    p = new;
    p.data = 17;
    $display("REF local=%0d caller=%0d old=%0d", p.data, b.data, old_b.data);
  endtask

  initial begin
    a = new;
    a.data = 6;
    old_a = a;
    b = new;
    b.data = 6;
    old_b = b;
    via_input(a);
    via_ref(b);
    $display("RESULT a=%0d old_a=%0d b=%0d old_b=%0d",
             a.data, old_a.data, b.data, old_b.data);
    $finish;
  end
endmodule
