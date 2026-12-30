`timescale 1ns/1ps
module experiment;
  bit clk, fault;
  logic rst_n, req, ack;
  int cycle;

  always #5 clk = ~clk;
  // Inputs are stable across each rising edge.
  always @(posedge clk)
    $display("SAMPLE cycle=%0d ns=%0d rst_n=%0d req=%0d ack=%0d",
             cycle, $time, rst_n, req, ack);

  ap_reset: assert property (@(posedge clk) disable iff (!rst_n) req |=> ack)
    $display("HIT ap_reset cycle=%0d ns=%0d", cycle, $time);
  else
    $display("VIOLATION ap_reset cycle=%0d ns=%0d", cycle, $time);

  task automatic drive(bit rst_n_in, bit req_in, bit ack_in);
    cycle++;
    rst_n = rst_n_in;
    req = req_in;
    ack = ack_in;
    @(negedge clk);
  endtask

  initial begin
    fault = $test$plusargs("FAULT");
    $display("MODE fault=%0d", fault);
    // rst_n, req, ack
    drive(1, 0, 0);  // 1
    drive(1, 1, 0);  // 2
    drive(0, 0, 0);  // 3
    drive(0, 1, 0);  // 4
    drive(1, 1, 0);  // 5
    drive(1, 0, 1);  // 6
    drive(1, 1, 0);  // 7
    drive(1, 0, fault ? 0 : 1);  // 8
    drive(1, 0, 1);  // 9
    $finish;
  end
endmodule
