// Constrained-random testbench for apb_top with a cycle-accurate reference model.
// Plusargs: +seed=<n> (default 1), +n=<transfers> (default 3000)
// The model below is written from docs/spec.md, not copied from the RTL.
`timescale 1ns/1ps
module apb_rand_tb;
  logic        pclk = 0;
  logic        presetn = 0;
  logic        psel = 0, penable = 0, pwrite = 0;
  logic [7:0]  paddr = 0;
  logic [31:0] pwdata = 0;
  wire  [31:0] prdata;
  wire         pready, pslverr;

  apb_top dut (.*);

  always #5 pclk = ~pclk;

  // ------------------------------------------------------------------
  // Random numbers: xorshift32, so results do not depend on the simulator
  // ------------------------------------------------------------------
  logic [31:0] rs;     // stimulus generator state
  logic [31:0] rr;     // reset generator state

  function automatic logic [31:0] next32(input logic [31:0] x);
    logic [31:0] y;
    begin
      y = x;
      y = y ^ (y << 13);
      y = y ^ (y >> 17);
      y = y ^ (y << 5);
      next32 = y;
    end
  endfunction

  task automatic rnd(output logic [31:0] r);
    begin rs = next32(rs); r = rs; end
  endtask

  // ------------------------------------------------------------------
  // Reference model state
  // ------------------------------------------------------------------
  logic        m_en, m_wr, m_done, m_err, m_busy;
  logic [1:0]  m_cnt;
  logic [9:0]  m_addr;
  logic [31:0] m_wdata, m_rdata;
  logic [31:0] m_mem [0:1023];

  integer errors = 0;
  integer checks = 0;
  logic   armed  = 0;     // checking starts after the first reset release

  // event counters (show what the random run exercised)
  integer ev_ops = 0, ev_start_ok = 0, ev_start_err_en = 0, ev_start_err_busy = 0;
  integer ev_ignored_busy = 0, ev_setclr_done = 0;
  integer ev_reset_busy = 0, ev_pslverr = 0, ev_rdata_reads = 0;

  task automatic fail(input string what, input logic [31:0] got, input logic [31:0] exp);
    begin
      errors = errors + 1;
      if (errors <= 10)
        $display("FAIL: %s: got %h expected %h (t=%0t)", what, got, exp, $time);
    end
  endtask

  task automatic chk(input string what, input logic [31:0] got, input logic [31:0] exp);
    begin
      checks = checks + 1;
      if (got !== exp) fail(what, got, exp);
    end
  endtask

  function automatic logic [31:0] model_read(input logic [5:0] idx);
    begin
      case (idx)
        6'd0:    model_read = {29'd0, m_wr, 1'b0, m_en};
        6'd1:    model_read = {29'd0, m_err, m_done, m_busy};
        6'd2:    model_read = {22'd0, m_addr};
        6'd3:    model_read = m_wdata;
        6'd4:    model_read = m_rdata;
        6'd5:    model_read = 32'hAB1E0001;
        default: model_read = 32'd0;
      endcase
    end
  endfunction

  // next-state variables
  logic        n_en, n_wr, n_done, n_err, n_busy;
  logic [1:0]  n_cnt;
  logic [9:0]  n_addr;
  logic [31:0] n_wdata, n_rdata;
  logic        acc, w, exp_err, done_set, err_set, clr_done, clr_err;
  logic [5:0]  idx;
  logic [31:0] exp_rd;

  integer k;
  initial begin
    for (k = 0; k < 1024; k = k + 1) begin
      m_mem[k] = 32'd0;
      dut.u_sram.mem[k] = 32'd0;      // backdoor: power-up contents known, so no X reaches RDATA
    end
  end

  always @(posedge pclk or negedge presetn) begin
    if (!presetn) begin
      if (m_busy === 1'b1) ev_reset_busy = ev_reset_busy + 1;
      m_en = 0; m_wr = 0; m_done = 0; m_err = 0; m_busy = 0; m_cnt = 0;
      m_addr = 0; m_wdata = 0; m_rdata = 0;
    end else begin
      acc = psel && penable;
      w   = acc && pwrite;
      idx = paddr[7:2];

      // ---- check outputs against the model (pre-edge state) ----
      if (armed) begin
        exp_err = acc && ((idx > 6'd5) || (w && (idx == 6'd4 || idx == 6'd5)));
        chk("PREADY", pready, 1'b1);
        chk("PSLVERR", pslverr, exp_err);
        if (acc && !pwrite) begin
          exp_rd = exp_err ? 32'd0 : model_read(idx);
          chk("PRDATA", prdata, exp_rd);
          if (idx == 6'd4) ev_rdata_reads = ev_rdata_reads + 1;
        end
        if ((^{prdata, pready, pslverr}) === 1'bx) fail("X on outputs", {prdata}, 32'd0);
        if (exp_err) ev_pslverr = ev_pslverr + 1;
      end

      // ---- update the model ----
      n_en = m_en; n_wr = m_wr; n_done = m_done; n_err = m_err;
      n_busy = m_busy; n_cnt = m_cnt; n_addr = m_addr; n_wdata = m_wdata; n_rdata = m_rdata;
      done_set = 0; err_set = 0; clr_done = 0; clr_err = 0;

      // operation in flight
      if (m_busy) begin
        if (m_cnt == 2'd2) begin
          n_busy = 0; n_cnt = 0; done_set = 1;
          ev_ops = ev_ops + 1;
          if (m_wr) m_mem[m_addr] = m_wdata;
          else      n_rdata = m_mem[m_addr];
        end else begin
          n_cnt = m_cnt + 2'd1;
        end
      end

      // register writes
      if (w) begin
        case (idx)
          6'd0: begin
            n_en = pwdata[0];
            if (!m_busy) n_wr = pwdata[2]; else if (pwdata[2] != m_wr) ev_ignored_busy = ev_ignored_busy + 1;
            if (pwdata[1]) begin
              if (m_en && !m_busy) begin
                n_busy = 1; n_cnt = 0; ev_start_ok = ev_start_ok + 1;
              end else begin
                err_set = 1;
                if (!m_en) ev_start_err_en = ev_start_err_en + 1;
                else       ev_start_err_busy = ev_start_err_busy + 1;
              end
            end
          end
          6'd1: begin
            clr_done = pwdata[1];
            clr_err  = pwdata[2];
          end
          6'd2: if (!m_busy) n_addr  = pwdata[9:0]; else if (pwdata[9:0] != m_addr)  ev_ignored_busy = ev_ignored_busy + 1;
          6'd3: if (!m_busy) n_wdata = pwdata;      else if (pwdata != m_wdata)       ev_ignored_busy = ev_ignored_busy + 1;
          default: ;    // RDATA, ID and illegal addresses: write ignored
        endcase
      end

      // set wins over clear
      if (done_set && clr_done) ev_setclr_done = ev_setclr_done + 1;
      if (done_set)      n_done = 1; else if (clr_done) n_done = 0;
      if (err_set)       n_err  = 1; else if (clr_err)  n_err  = 0;

      m_en = n_en; m_wr = n_wr; m_done = n_done; m_err = n_err;
      m_busy = n_busy; m_cnt = n_cnt; m_addr = n_addr; m_wdata = n_wdata; m_rdata = n_rdata;
    end
  end

  // ------------------------------------------------------------------
  // APB transfers (back to back; idle cycles are added by the caller)
  // ------------------------------------------------------------------
  task automatic apb_xfer(input logic wr, input logic [7:0] a, input logic [31:0] d);
    begin
      psel = 1; penable = 0; pwrite = wr; paddr = a; pwdata = d;
      @(posedge pclk); #1;
      penable = 1;
      @(posedge pclk); #1;
      psel = 0; penable = 0; pwrite = 0;
    end
  endtask

  task automatic idle(input integer n);
    begin
      repeat (n) begin @(posedge pclk); #1; end
    end
  endtask

  // ------------------------------------------------------------------
  // Stimulus
  // ------------------------------------------------------------------
  localparam [7:0] CTRL = 8'h00, STATUS = 8'h04, ADDR = 8'h08,
                   WDATA = 8'h0C, RDATA = 8'h10, ID = 8'h14;

  integer seed, ntrans, i;
  logic [31:0] r, r2, r3;
  logic [7:0]  a;
  logic [31:0] d;

  initial begin
    if (!$value$plusargs("seed=%d", seed)) seed = 1;
    if (!$value$plusargs("n=%d", ntrans))  ntrans = 3000;
    rs = next32(seed * 32'h9E3779B1 + 32'd12345);
    rr = next32(seed * 32'h85EBCA6B + 32'd777);
    if (rs == 0) rs = 32'd1;
    if (rr == 0) rr = 32'd1;

    repeat (3) @(posedge pclk);
    #1 presetn = 1;
    @(posedge pclk); #1;
    armed = 1;

    for (i = 0; i < ntrans; i = i + 1) begin
      rnd(r);
      rnd(r2);
      rnd(r3);
      case (r[6:0] % 100)
        // CTRL write: favour EN/START/WR combinations
        0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24: begin
          case (r2[2:0])
            3'd0: d = 32'h0000_0003;
            3'd1: d = 32'h0000_0007;
            3'd2: d = 32'h0000_0001;
            3'd3: d = 32'h0000_0005;
            3'd4: d = 32'h0000_0000;
            3'd5: d = 32'h0000_0002;
            3'd6: d = 32'h0000_0006;
            default: d = r3;
          endcase
          apb_xfer(1, CTRL, d);
        end
        // ADDR write: small range most of the time so reads hit written words
        25,26,27,28,29,30,31,32,33,34,35,36,37,38,39: begin
          d = (r2[3:0] == 0) ? r3 : {28'd0, r3[3:0]};
          apb_xfer(1, ADDR, d);
        end
        // WDATA write
        40,41,42,43,44,45,46,47,48,49: begin
          d = (r2[1:0] == 0) ? 32'hFFFF_FFFF : (r2[1:0] == 1) ? 32'h0000_0000 : r3;
          apb_xfer(1, WDATA, d);
        end
        // STATUS write (write-1-to-clear)
        50,51,52,53,54,55,56,57: begin
          d = (r2[2:0] == 0) ? r3 : {29'd0, r3[2:0]};
          apb_xfer(1, STATUS, d);
        end
        // read a legal register, weighted to STATUS and RDATA
        58,59,60,61,62,63,64,65,66,67,68,69,70,71,72,73,74,75,76,77,78,79: begin
          case (r2[2:0])
            3'd0: a = CTRL;
            3'd1, 3'd2, 3'd3: a = STATUS;
            3'd4: a = ADDR;
            3'd5: a = WDATA;
            3'd6: a = RDATA;
            default: a = ID;
          endcase
          apb_xfer(0, a, 32'd0);
        end
        // read an illegal / aliased address
        80,81,82,83,84,85: begin
          a = {r2[7:2], 2'b00};
          if (a <= 8'h14) a = a + 8'h18;
          apb_xfer(0, (r3[0] ? a : a | {6'd0, r3[2:1]}), 32'd0);
        end
        // write to a read-only register or an illegal address
        86,87,88,89: begin
          a = (r2[1:0] == 0) ? RDATA : (r2[1:0] == 1) ? ID : {r3[7:2], 2'b00};
          apb_xfer(1, a, r3);
        end
        // completely random access
        90,91,92: apb_xfer(r2[0], r3[7:0], r2);
        // asynchronous reset pulse at a random point in the cycle
        93,94: begin
          @(posedge pclk); #(1 + r2[1:0]);
          presetn = 0;
          #(2 + r2[3:2]);
          presetn = 1;
          @(posedge pclk); #1;
        end
        // operation burst: START, a short wait of 0..3 cycles, then a STATUS or register access.
        // This lines accesses up with the cycle in which the operation completes.
        95,96,97: begin
          if (r3[0]) apb_xfer(1, CTRL, 32'h1);
          apb_xfer(1, CTRL, r2[0] ? 32'h7 : 32'h3);
          idle(r2[2:1]);
          case (r2[4:3])
            2'd0: apb_xfer(1, STATUS, 32'h2);
            2'd1: apb_xfer(1, STATUS, 32'h6);
            2'd2: apb_xfer(0, STATUS, 32'd0);
            2'd3: apb_xfer(1, (r3[1] ? ADDR : WDATA), r3);
          endcase
        end
        // idle
        default: idle(1 + r2[1:0]);
      endcase
      // random gap between transfers: back to back half of the time
      if (r3[9:8] == 2'b00) idle(1 + r3[11:10]);
    end

    idle(10);
    $display("EVENTS ops=%0d start_ok=%0d start_err_en=%0d start_err_busy=%0d ignored_busy=%0d setclr_done=%0d reset_busy=%0d pslverr=%0d rdata_reads=%0d",
             ev_ops, ev_start_ok, ev_start_err_en, ev_start_err_busy, ev_ignored_busy,
             ev_setclr_done, ev_reset_busy, ev_pslverr, ev_rdata_reads);
    if (errors == 0) $display("RESULT: PASS seed=%0d checks=%0d", seed, checks);
    else             $display("RESULT: FAIL seed=%0d checks=%0d errors=%0d", seed, checks, errors);
    $finish;
  end

  initial begin
    #200_000_000;
    $display("RESULT: FAIL seed=%0d TIMEOUT", seed);
    $finish;
  end
endmodule
