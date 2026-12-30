`timescale 1ns/1ps
// Passive checker for this bridge's one outstanding, word-aligned,
// full-strobe traffic. Use only handshakes visible at the DUT pins.
module lab_probe;
  `define A tb_top.axi_if
  `define P tb_top.apb_if
  typedef enum {IDLE, SETUP, ACCESS, RESPONSE} state_t;
  state_t phase = IDLE;
  bit wr, err;
  int n, errors_injected, writes, waits, wait_cycles;
  logic [31:0] addr, data;
  logic [31:0] memory[bit [31:0]];

  always @(posedge tb_top.aclk) if (tb_top.aresetn) begin
    if (phase != ACCESS && `P.penable) $fatal(1, "PROBE_FAIL PENABLE without setup");
    if (phase != RESPONSE && (`A.bvalid || `A.rvalid)) $fatal(1, "PROBE_FAIL early AXI response");
    case (phase)
      IDLE: begin
        if (`P.psel) $fatal(1, "PROBE_FAIL PSEL without AXI request");
        if (`A.awvalid && `A.awready) begin
          if ({`A.wvalid,`A.wready,`A.wstrb} !== 6'b111111)
            $fatal(1, "PROBE_FAIL expected simultaneous full-word write");
          wr = 1;
          addr = `A.awaddr;
          data = `A.wdata;
          phase = SETUP;
        end else if (`A.arvalid && `A.arready) begin
          wr = 0;
          addr = `A.araddr;
          data = memory.exists(addr) ? memory[addr] : 32'hdeadbeef;
          phase = SETUP;
        end
      end
      SETUP, ACCESS: begin
        if (`P.psel !== 1'b1 || `P.penable !== (phase == ACCESS) ||
            `P.paddr !== addr || `P.pwrite !== wr || $isunknown({addr,data}))
          $fatal(1, "PROBE_FAIL APB phase or control changed");
        if (wr && (`P.pwdata !== data || `P.pstrb !== 4'hf))
          $fatal(1, "PROBE_FAIL wrong APB write");
        if (phase == SETUP) phase = ACCESS;
        else if (`P.pready === 1'b1) begin
          if ($isunknown(`P.pslverr)) $fatal(1, "PROBE_FAIL unknown response");
          err = `P.pslverr;
          if (err) errors_injected++;
          else if (wr) memory[addr] = data;
          else if (`P.prdata !== data) $fatal(1, "PROBE_FAIL APB memory mismatch");
          phase = RESPONSE;
        end else begin
          if (`P.pready !== 1'b0) $fatal(1, "PROBE_FAIL unknown ready");
          wait_cycles++;
          waits++;
        end
      end
      RESPONSE: begin
        if (`P.psel || `A.bvalid !== wr || `A.rvalid !== !wr)
          $fatal(1, "PROBE_FAIL response channel");
        if ((wr ? `A.bresp : `A.rresp) !== (err ? 2'b10 : 2'b00))
          $fatal(1, "PROBE_FAIL response mapping");
        if (!wr && !err && `A.rdata !== data) $fatal(1, "PROBE_FAIL read data mismatch");
        if (wr ? `A.bready : `A.rready) begin
          writes += wr;
          n++;
          $display("BRIDGE_TRACE n=%0d write=%0d addr=%08h wait=%0d err=%0d", n, wr, addr, wait_cycles, err);
          wait_cycles = 0;
          phase = IDLE;
        end
      end
    endcase
  end
  final $display("BRIDGE_CHECK n=%0d writes=%0d err=%0d waits=%0d pending=%0d", n, writes, errors_injected, waits, phase != IDLE);
  `undef A
  `undef P
endmodule
