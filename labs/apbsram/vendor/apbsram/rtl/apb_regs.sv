// APB3 slave register block. See docs/spec.md for the register map and behaviour.
module apb_regs (
  input  logic        pclk,
  input  logic        presetn,
  input  logic        psel,
  input  logic        penable,
  input  logic        pwrite,
  input  logic [7:0]  paddr,
  input  logic [31:0] pwdata,
  output logic [31:0] prdata,
  output logic        pready,
  output logic        pslverr,
  // SRAM controller side
  output logic        sram_start,
  output logic        sram_wr,
  output logic [9:0]  sram_addr,
  output logic [31:0] sram_wdata,
  input  logic        sram_busy,
  input  logic        sram_done,
  input  logic [31:0] sram_rdata
);
  localparam logic [5:0] A_CTRL   = 6'd0;
  localparam logic [5:0] A_STATUS = 6'd1;
  localparam logic [5:0] A_ADDR   = 6'd2;
  localparam logic [5:0] A_WDATA  = 6'd3;
  localparam logic [5:0] A_RDATA  = 6'd4;
  localparam logic [5:0] A_ID     = 6'd5;
  localparam logic [31:0] ID_VALUE = 32'hAB1E0001;

  logic        en_q, wr_q, done_q, err_q;
  logic [9:0]  addr_q;
  logic [31:0] wdata_q;

  wire [5:0] widx   = paddr[7:2];            // PADDR[1:0] are ignored
  wire       access = psel && penable;
  wire       wr_acc = access && pwrite;

  wire valid_addr = (widx <= A_ID);
  wire ro_write   = wr_acc && ((widx == A_RDATA) || (widx == A_ID));

  assign pready  = 1'b1;
  assign pslverr = access && (!valid_addr || ro_write);

  wire ctrl_wr   = wr_acc && (widx == A_CTRL);
  wire status_wr = wr_acc && (widx == A_STATUS);
  wire start_req = ctrl_wr && pwdata[1];

  // START is judged against EN as it was before this write.
  assign sram_start = start_req && en_q && !sram_busy;
  wire   start_err  = start_req && (!en_q || sram_busy);

  assign sram_wr    = wr_q;
  assign sram_addr  = addr_q;
  assign sram_wdata = wdata_q;

  always_ff @(posedge pclk or negedge presetn) begin
    if (!presetn) begin
      en_q    <= 1'b0;
      wr_q    <= 1'b0;
      done_q  <= 1'b0;
      err_q   <= 1'b0;
      addr_q  <= 10'd0;
      wdata_q <= 32'd0;
    end else begin
      if (ctrl_wr) begin
        en_q <= pwdata[0];
        if (!sram_busy) wr_q <= pwdata[2];
      end
      if (wr_acc && (widx == A_ADDR)  && !sram_busy) addr_q  <= pwdata[9:0];
      if (wr_acc && (widx == A_WDATA) && !sram_busy) wdata_q <= pwdata;

      // Set wins over clear when both happen in the same cycle.
      if (sram_done)                          done_q <= 1'b1;
      else if (status_wr && pwdata[1])        done_q <= 1'b0;

      if (start_err)                          err_q  <= 1'b1;
      else if (status_wr && pwdata[2])        err_q  <= 1'b0;
    end
  end

  always_comb begin
    prdata = 32'd0;
    if (psel && !pwrite) begin
      case (widx)
        A_CTRL:   prdata = {29'd0, wr_q, 1'b0, en_q};
        A_STATUS: prdata = {29'd0, err_q, done_q, sram_busy};
        A_ADDR:   prdata = {22'd0, addr_q};
        A_WDATA:  prdata = wdata_q;
        A_RDATA:  prdata = sram_rdata;
        A_ID:     prdata = ID_VALUE;
        default:  prdata = 32'd0;
      endcase
    end
  end
endmodule
