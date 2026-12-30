// Directed self-checking testbench for apb_top.
`timescale 1ns/1ps
module apb_tb;
  logic        pclk = 0;
  logic        presetn = 0;
  logic        psel = 0, penable = 0, pwrite = 0;
  logic [7:0]  paddr = 0;
  logic [31:0] pwdata = 0;
  wire  [31:0] prdata;
  wire         pready, pslverr;

  apb_top dut (.*);

  always #5 pclk = ~pclk;

  integer errors = 0;
  integer checks = 0;
  integer busy_cycles = 0;
  always @(posedge pclk) if (dut.u_sram.busy) busy_cycles <= busy_cycles + 1;

  // register offsets
  localparam [7:0] CTRL = 8'h00, STATUS = 8'h04, ADDR = 8'h08,
                   WDATA = 8'h0C, RDATA = 8'h10, ID = 8'h14;

  task automatic check(input string what, input logic [31:0] got, input logic [31:0] exp);
    begin
      checks = checks + 1;
      if (got !== exp) begin
        errors = errors + 1;
        $display("FAIL: %s: got %h expected %h (t=%0t)", what, got, exp, $time);
      end
    end
  endtask

  // APB transfers. Each task starts just after a clock edge and ends just after one,
  // so consecutive calls are back to back (no idle cycle in between).
  // One APB write transfer (setup phase then access phase).
  task automatic apb_write(input [7:0] a, input [31:0] d, output logic err);
    begin
      psel = 1; penable = 0; pwrite = 1; paddr = a; pwdata = d;
      @(posedge pclk); #1;
      penable = 1;
      @(posedge pclk);          // end of access phase: sample PSLVERR here
      err = pslverr;
      #1 psel = 0; penable = 0; pwrite = 0;
    end
  endtask

  // One APB read transfer.
  task automatic apb_read(input [7:0] a, output logic [31:0] d, output logic err);
    begin
      psel = 1; penable = 0; pwrite = 0; paddr = a;
      @(posedge pclk); #1;
      penable = 1;
      @(posedge pclk);          // end of access phase: sample PRDATA and PSLVERR
      d = prdata;
      err = pslverr;
      #1 psel = 0; penable = 0;
    end
  endtask

  logic [31:0] v;
  logic        e;

  task automatic wr_ok(input string n, input [7:0] a, input [31:0] d);
    begin apb_write(a, d, e); check({n, " PSLVERR"}, e, 1'b0); end
  endtask

  task automatic rd_chk(input string n, input [7:0] a, input [31:0] exp);
    begin
      apb_read(a, v, e);
      check({n, " data"}, v, exp);
      check({n, " PSLVERR"}, e, 1'b0);
    end
  endtask

  // Poll STATUS until DONE is set (bit 1), with a timeout.
  task automatic wait_done;
    integer n;
    begin
      n = 0;
      v = 0;
      while (!v[1] && n < 50) begin
        apb_read(STATUS, v, e);
        n = n + 1;
      end
      check("operation finished before timeout", n < 50, 1'b1);
    end
  endtask

  task automatic do_write_op(input [9:0] a, input [31:0] d);
    begin
      wr_ok("ADDR",  ADDR,  {22'd0, a});
      wr_ok("WDATA", WDATA, d);
      wr_ok("START write op", CTRL, 32'h0000_0007);   // EN | START | WR
      wait_done();
      wr_ok("clear DONE", STATUS, 32'h2);
    end
  endtask

  task automatic do_read_op(input [9:0] a, input [31:0] exp);
    begin
      wr_ok("ADDR", ADDR, {22'd0, a});
      wr_ok("START read op", CTRL, 32'h0000_0003);    // EN | START, WR=0
      wait_done();
      rd_chk("RDATA", RDATA, exp);
      wr_ok("clear DONE", STATUS, 32'h2);
    end
  endtask

  integer i;
  integer pass;
  logic [31:0] model [0:1023];
  logic [9:0]  ra;
  logic [31:0] rd;
  logic [31:0] saved_rdata;

  initial begin
    // ---- reset ----
    repeat (3) @(posedge pclk);
    #1 presetn = 1;
    @(posedge pclk); #1;

    // ---- 1. reset values ----
    rd_chk("reset CTRL",   CTRL,   32'h0);
    rd_chk("reset STATUS", STATUS, 32'h0);
    rd_chk("reset ADDR",   ADDR,   32'h0);
    rd_chk("reset WDATA",  WDATA,  32'h0);
    rd_chk("reset RDATA",  RDATA,  32'h0);
    rd_chk("ID",           ID,     32'hAB1E0001);

    // ---- 2. read/write registers ----
    wr_ok("ADDR full", ADDR, 32'hFFFF_FFFF);
    rd_chk("ADDR upper bits read 0", ADDR, 32'h0000_03FF);
    wr_ok("WDATA", WDATA, 32'hA5A5_5A5A);
    rd_chk("WDATA readback", WDATA, 32'hA5A5_5A5A);
    wr_ok("CTRL EN+WR (no start)", CTRL, 32'h0000_0005);
    rd_chk("CTRL readback (START reads 0)", CTRL, 32'h0000_0005);
    wr_ok("CTRL EN only", CTRL, 32'h0000_0001);   // EN must be set before START

    // ---- 3. write op then read op, exact busy time ----
    busy_cycles = 0;
    do_write_op(10'd5, 32'hDEAD_BEEF);
    check("busy exactly 3 cycles", busy_cycles, 3);
    do_read_op(10'd5, 32'hDEAD_BEEF);

    // ---- 4. START with EN=0 sets ERR and starts nothing ----
    wr_ok("EN off", CTRL, 32'h0);
    busy_cycles = 0;
    wr_ok("START with EN=0", CTRL, 32'h0000_0002);
    repeat (6) @(posedge pclk);
    check("no operation started", busy_cycles, 0);
    rd_chk("ERR set, DONE clear", STATUS, 32'h4);
    wr_ok("clear ERR", STATUS, 32'h4);
    rd_chk("ERR cleared", STATUS, 32'h0);

    // START and EN set in the same write: EN was 0 before, so it is refused
    busy_cycles = 0;
    wr_ok("EN+START in one write", CTRL, 32'h0000_0003);
    repeat (6) @(posedge pclk);
    check("no operation from EN+START write", busy_cycles, 0);
    rd_chk("ERR set", STATUS, 32'h4);
    rd_chk("EN is now 1", CTRL, 32'h0000_0001);
    wr_ok("clear ERR", STATUS, 32'h4);

    // BUSY is visible in STATUS right after START, and clear again when DONE is set
    wr_ok("start read", CTRL, 32'h0000_0003);
    rd_chk("BUSY visible right after START", STATUS, 32'h1);
    wait_done();
    rd_chk("BUSY clear, DONE set", STATUS, 32'h2);
    wr_ok("clear DONE", STATUS, 32'h2);

    // ---- 5. START while BUSY sets ERR, first operation completes ----
    wr_ok("EN on", CTRL, 32'h0000_0001);
    wr_ok("ADDR", ADDR, 32'd9);
    wr_ok("WDATA", WDATA, 32'h1234_5678);
    wr_ok("start write", CTRL, 32'h0000_0007);
    wr_ok("START while busy", CTRL, 32'h0000_0007);
    wait_done();
    rd_chk("ERR and DONE set", STATUS, 32'h6);
    wr_ok("clear both", STATUS, 32'h6);
    do_read_op(10'd9, 32'h1234_5678);

    // ---- 6. writes to ADDR / WDATA / WR while BUSY are ignored ----
    // A transfer takes 2 cycles and an operation keeps BUSY high for 3, so the
    // write that follows START immediately lands inside the busy window.
    wr_ok("ADDR", ADDR, 32'd20);
    wr_ok("WDATA", WDATA, 32'hCAFE_F00D);
    wr_ok("start write", CTRL, 32'h0000_0007);
    wr_ok("ADDR while busy", ADDR, 32'd21);
    wait_done();
    rd_chk("ADDR unchanged", ADDR, 32'd20);
    wr_ok("clear DONE", STATUS, 32'h2);
    wr_ok("start write", CTRL, 32'h0000_0007);
    wr_ok("WDATA while busy", WDATA, 32'h0BAD_0BAD);
    wait_done();
    rd_chk("WDATA unchanged", WDATA, 32'hCAFE_F00D);
    wr_ok("clear DONE", STATUS, 32'h2);
    wr_ok("start write", CTRL, 32'h0000_0007);
    wr_ok("CTRL WR=0 while busy", CTRL, 32'h0000_0001);
    wait_done();
    rd_chk("WR bit unchanged", CTRL, 32'h0000_0005);   // EN=1, WR=1 (WR write ignored)
    wr_ok("clear DONE", STATUS, 32'h2);
    do_read_op(10'd20, 32'hCAFE_F00D);   // operations above were writes of CAFEF00D to 20

    // ---- 7. W1C only clears the bits written as 1 ----
    wr_ok("EN off", CTRL, 32'h0);
    wr_ok("provoke ERR", CTRL, 32'h0000_0002);
    wr_ok("EN on", CTRL, 32'h0000_0001);
    wr_ok("start read", CTRL, 32'h0000_0003);
    wait_done();
    rd_chk("ERR and DONE", STATUS, 32'h6);
    wr_ok("clear DONE only", STATUS, 32'h2);
    rd_chk("ERR remains", STATUS, 32'h4);
    wr_ok("write 0 to STATUS", STATUS, 32'h0);
    rd_chk("ERR still set", STATUS, 32'h4);
    wr_ok("clear ERR", STATUS, 32'h4);
    // both set again, then clear ERR only
    wr_ok("start read", CTRL, 32'h0000_0003);
    wr_ok("START while busy", CTRL, 32'h0000_0003);
    wait_done();
    rd_chk("ERR and DONE", STATUS, 32'h6);
    wr_ok("clear ERR only", STATUS, 32'h4);
    rd_chk("DONE remains", STATUS, 32'h2);
    wr_ok("clear DONE", STATUS, 32'h2);

    // B: DONE set and clear in the same cycle, set wins
    wr_ok("start read", CTRL, 32'h0000_0003);
    @(posedge pclk); #1;                       // one idle cycle
    wr_ok("clear DONE in the cycle it is set", STATUS, 32'h2);
    rd_chk("set wins over clear", STATUS, 32'h2);
    wr_ok("clear DONE", STATUS, 32'h2);

    // ---- 8. bad accesses signal PSLVERR ----
    apb_read(RDATA, saved_rdata, e);
    apb_read(8'h18, v, e);
    check("read past ID: data", v, 32'h0);
    check("read past ID: PSLVERR", e, 1'b1);
    apb_read(8'hFC, v, e);
    check("read 0xFC: data", v, 32'h0);
    check("read 0xFC: PSLVERR", e, 1'b1);
    apb_read(8'h80, v, e);
    check("read 0x80 (no alias of CTRL): data", v, 32'h0);
    check("read 0x80: PSLVERR", e, 1'b1);
    apb_read(8'h84, v, e);
    check("read 0x84 (no alias of STATUS): data", v, 32'h0);
    check("read 0x84: PSLVERR", e, 1'b1);
    apb_read(8'h94, v, e);
    check("read 0x94 (no alias of ID): data", v, 32'h0);
    check("read 0x94: PSLVERR", e, 1'b1);
    apb_write(8'h1C, 32'h1, e);
    check("write 0x1C: PSLVERR", e, 1'b1);
    apb_write(RDATA, 32'h1111_1111, e);
    check("write RDATA: PSLVERR", e, 1'b1);
    apb_write(ID, 32'h2222_2222, e);
    check("write ID: PSLVERR", e, 1'b1);
    rd_chk("ID unchanged", ID, 32'hAB1E0001);
    rd_chk("RDATA unchanged", RDATA, saved_rdata);

    // ---- 9. random write/read against a model ----
    for (i = 0; i < 1024; i = i + 1) model[i] = 32'hx;
    for (i = 0; i < 60; i = i + 1) begin
      ra = $urandom_range(0, 1023);
      rd = $urandom;
      model[ra] = rd;
      do_write_op(ra, rd);
    end
    // Read every written address back twice: a read operation must not change memory.
    for (pass = 0; pass < 2; pass = pass + 1) begin
      for (i = 0; i < 1024; i = i + 1) begin
        if (^model[i] !== 1'bx) do_read_op(i[9:0], model[i]);
      end
    end

    // ---- 10. reset in the middle of an operation ----
    wr_ok("ADDR", ADDR, 32'd7);
    wr_ok("WDATA", WDATA, 32'hFFFF_0000);
    wr_ok("start write", CTRL, 32'h0000_0007);
    @(posedge pclk); #1 presetn = 0;
    @(posedge pclk); #1 presetn = 1;
    rd_chk("CTRL after reset",   CTRL,   32'h0);
    rd_chk("STATUS after reset", STATUS, 32'h0);
    rd_chk("ADDR after reset",   ADDR,   32'h0);
    rd_chk("WDATA after reset",  WDATA,  32'h0);
    rd_chk("RDATA after reset",  RDATA,  32'h0);

    $display("%0d checks, %0d errors", checks, errors);
    if (errors == 0) $display("ALL TESTS PASSED");
    else             $display("TESTS FAILED");
    $finish;
  end

  initial begin
    #5_000_000;
    $display("TIMEOUT");
    $finish;
  end
endmodule
