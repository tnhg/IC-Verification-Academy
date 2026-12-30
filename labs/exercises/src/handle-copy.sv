class packet;
  int data;
endclass

module experiment;
  packet a, alias_handle, saved;

  initial begin
    a = new;
    a.data = 6;
    alias_handle = a;
    saved = new;
    saved.data = a.data;
    alias_handle.data = 9;
    $display("RESULT a=%0d alias=%0d saved=%0d",
             a.data, alias_handle.data, saved.data);
    $finish;
  end
endmodule
