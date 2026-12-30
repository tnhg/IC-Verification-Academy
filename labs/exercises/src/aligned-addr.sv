class request;
  rand bit [7:0] addr;

  constraint window {
    addr inside {[8'h10:8'h1f]};
    addr[1:0] == 2'b00;
  }
endclass

module experiment;
  request req;

  initial begin
    req = new;
    if (!req.randomize() with {addr > 8'h10; addr < 8'h18;})
      $fatal(1, "No legal address");
    $display("RESULT addr=0x%02h", req.addr);
    $finish;
  end
endmodule
