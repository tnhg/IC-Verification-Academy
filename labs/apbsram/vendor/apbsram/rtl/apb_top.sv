// Device under test: APB register block + SRAM controller.
module apb_top (
  input  logic        pclk,
  input  logic        presetn,
  input  logic        psel,
  input  logic        penable,
  input  logic        pwrite,
  input  logic [7:0]  paddr,
  input  logic [31:0] pwdata,
  output logic [31:0] prdata,
  output logic        pready,
  output logic        pslverr
);
  logic        start, wr, busy, done;
  logic [9:0]  addr;
  logic [31:0] wdata, rdata;

  apb_regs u_regs (
    .pclk(pclk), .presetn(presetn),
    .psel(psel), .penable(penable), .pwrite(pwrite),
    .paddr(paddr), .pwdata(pwdata),
    .prdata(prdata), .pready(pready), .pslverr(pslverr),
    .sram_start(start), .sram_wr(wr), .sram_addr(addr), .sram_wdata(wdata),
    .sram_busy(busy), .sram_done(done), .sram_rdata(rdata)
  );

  sram_ctrl u_sram (
    .pclk(pclk), .presetn(presetn),
    .start(start), .wr(wr), .addr(addr), .wdata(wdata),
    .busy(busy), .done(done), .rdata(rdata)
  );
endmodule
