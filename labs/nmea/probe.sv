// Independent transaction FIFO test. Take the snapshot just before the edge.
// Show valid data only. The first tick resets the FIFO and is not a read.
module probe;
  bit clk, rst = 1, wr, commit, abort, rd_ready;
  bit [7:0] wr_data;
  logic rd_valid, overflow;
  logic [7:0] rd_data;
  int tick = 0;
  nmea_fifo #(.DEPTH(4)) dut (.*);
  initial forever #5 clk = ~clk;

  // Keeping valid high is necessary but does not protect the promised byte.
  a_hold_byte: assert property (@(posedge clk) disable iff (rst)
    rd_valid && !rd_ready |=> rd_valid && $stable(rd_data)
  ) else $fatal(1, "HOLD_VIOLATION tick=%0d", tick);

  task automatic drive(input bit reset_now, input int value,
                       input bit release_pkt, cancel_pkt, accept);
    @(negedge clk);
    rst = reset_now;
    wr = value >= 0;
    wr_data = wr ? value[7:0] : 8'h00;
    commit = release_pkt;
    abort = cancel_pkt;
    rd_ready = accept;
    #1;
    $display("TRACE tick=%0d rst=%0b wr=%0b in=%02x commit=%0b abort=%0b ready=%0b valid=%0b out=%02x ovf=%0b",
             tick, rst, wr, wr_data, commit, abort, rd_ready, rd_valid,
             rd_valid ? rd_data : 8'h00, overflow);
    @(posedge clk);
    #1;
    tick++;
  endtask

  initial begin
    // reset, input byte (-1 = idle), commit, abort, ready
    drive(1, -1, 0, 0, 0);
    drive(0, 'hA1, 0, 0, 0);
    drive(0, 'hB2, 0, 0, 0);
    drive(0, 'hC3, 1, 0, 0);
    repeat (2) drive(0, -1, 0, 0, 0);
    drive(0, -1, 0, 0, 1);
    // The abort drops D4. E5 starts a new packet in the same cycle.
    drive(0, 'hD4, 0, 0, 0);
    drive(0, 'hE5, 0, 1, 1);
    drive(0, 'hF6, 1, 0, 1);
    repeat (2) drive(0, -1, 0, 0, 1);
    // Five bytes do not fit. No fragment may become visible.
    for (int i = 0; i < 5; i++) drive(0, 'h30+i, i == 4, 0, 1);
    drive(0, 'h7A, 1, 0, 0);
    drive(0, -1, 0, 0, 1);
    drive(0, -1, 0, 0, 1);
    // Interrupt a stalled packet. The next transaction must start clean.
    drive(0, 'h88, 1, 0, 0);
    drive(0, -1, 0, 0, 0);
    drive(1, -1, 0, 0, 0);
    drive(0, 'h99, 1, 0, 0);
    drive(0, -1, 0, 0, 1);
    drive(0, -1, 0, 0, 1);
    $display("PROBE COMPLETED ticks=%0d", tick);
    $finish;
  end
endmodule
