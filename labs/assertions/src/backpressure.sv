`timescale 1ns/1ps
module experiment;
  bit clk, fault;
  logic valid, ready;
  logic [7:0] data;
  int cycle;

  always #5 clk = ~clk;
  // Inputs are stable across each rising edge.
  always @(posedge clk)
    $display("SAMPLE cycle=%0d ns=%0d valid=%0d ready=%0d data=%0d",
             cycle, $time, valid, ready, data);

  ap_hold: assert property (@(posedge clk) (valid && !ready) |=> (valid && $stable(data)))
    $display("HIT ap_hold cycle=%0d ns=%0d", cycle, $time);
  else
    $display("VIOLATION ap_hold cycle=%0d ns=%0d", cycle, $time);

  task automatic drive(bit valid_in, bit ready_in, bit [7:0] data_in);
    cycle++;
    valid = valid_in;
    ready = ready_in;
    data = data_in;
    @(negedge clk);
  endtask

  initial begin
    fault = $test$plusargs("FAULT");
    $display("MODE fault=%0d", fault);
    // valid, ready, data
    drive(0, 0, 0);  // 1
    drive(1, 0, 42);  // 2
    drive(1, 0, 42);  // 3
    drive(1, 1, fault ? 43 : 42);  // 4
    drive(1, 1, 63);  // 5
    drive(1, 0, 11);  // 6
    drive(1, 1, 11);  // 7
    drive(0, 1, 0);  // 8
    $finish;
  end
endmodule
