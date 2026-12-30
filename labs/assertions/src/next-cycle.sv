`timescale 1ns/1ps
module experiment;
  bit clk, fault;
  logic req, ack;
  int cycle;

  always #5 clk = ~clk;
  // Inputs are stable across each rising edge.
  always @(posedge clk)
    $display("SAMPLE cycle=%0d ns=%0d req=%0d ack=%0d",
             cycle, $time, req, ack);

  ap_next: assert property (@(posedge clk) req |=> ack)
    $display("HIT ap_next cycle=%0d ns=%0d", cycle, $time);
  else
    $display("VIOLATION ap_next cycle=%0d ns=%0d", cycle, $time);

  task automatic drive(bit req_in, bit ack_in);
    cycle++;
    req = req_in;
    ack = ack_in;
    @(negedge clk);
  endtask

  initial begin
    fault = $test$plusargs("FAULT");
    $display("MODE fault=%0d", fault);
    // req, ack
    drive(0, 0);  // 1
    drive(1, 1);  // 2
    drive(0, 1);  // 3
    drive(1, 0);  // 4
    drive(0, 1);  // 5
    drive(1, 1);  // 6
    drive(0, fault ? 0 : 1);  // 7
    drive(0, 0);  // 8
    $finish;
  end
endmodule
