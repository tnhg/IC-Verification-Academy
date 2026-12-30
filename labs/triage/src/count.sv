`timescale 1ns/1ps
// Classroom counter variants. The fixture chooses the lane before reset.
module counter (
  input  logic clk, rst_n, valid, ready, mode,
  output logic [3:0] count
);
  always_ff @(posedge clk) begin
    if (!rst_n) count <= 4'd0;
    else if (mode ? valid : (valid && ready)) count <= count + 4'd1;
  end
endmodule

// A separate monitor publishes how many requests it believes were accepted.
module monitor (
  input  logic clk, rst_n, valid, ready, mode,
  output logic [3:0] published
);
  always_ff @(posedge clk) begin
    if (!rst_n) published <= 4'd0;
    else if (mode ? valid : (valid && ready)) published <= published + 4'd1;
  end
endmodule

module replay;
  bit clk;
  logic rst_n, valid, ready;
  wire [3:0] dut_count, seen_count;
  integer trial;
  integer checks = 0, errors = 0;
  always #5 clk = ~clk;

  counter dut(clk, rst_n, valid, ready, (trial == 2 || trial == 3), dut_count);
  monitor mon(clk, rst_n, valid, ready, (trial == 4), seen_count);

  task automatic sample(input int tick, input bit v, input bit r, input int want);
    @(negedge clk);
    rst_n = (tick != 0);
    valid = v;
    ready = r;
    @(posedge clk);
    #1;
    $display("TRACE tick=%0d rst_n=%b valid=%b ready=%b expected=%0d dut=%0d monitor=%0d",
             tick, rst_n, valid, ready, want, dut_count, seen_count);
    if (tick != 0 && trial != 5) begin
      checks++;
      if (dut_count !== want[3:0] || seen_count !== want[3:0]) begin
        errors++;
        $display("CHECK_FAIL tick=%0d expected=%0d got=%0d path=%s", tick, want,
                 dut_count !== want[3:0] ? dut_count : seen_count,
                 dut_count !== want[3:0] ? "dut" : "mon");
      end
    end
  endtask

  initial begin
    if (!$value$plusargs("TRIAL=%d",trial) || trial < 1 || trial > 5)
      $fatal(1,"Missing or invalid TRIAL");
    rst_n = 0;
    valid = 0;
    ready = 0;
    $display("PLAN trial=%0d planned=5",trial);
    sample(0,0,0,0);
    // The last column is a fixed independent lookup, never derived from the result.
    if (trial == 3) begin
      sample(1,0,1,0);
      sample(2,1,1,1);
      sample(3,1,1,2);
      sample(4,1,0,2);
      sample(5,1,1,3);
    end else begin
      sample(1,1,1,1);
      sample(2,1,0,1);
      sample(3,1,0,1);
      sample(4,1,1,2);
      sample(5,0,1,2);
    end
    $display("SUMMARY planned=5 checks=%0d errors=%0d",checks,errors);
    $finish;
  end
endmodule
