`timescale 1ns/1ps
// Deterministic checks independent of the author's jitter, seed and reset logic.
module guard;
  reg rst_n=1, ws=0, rd=0, level=0, valid=0;
  reg [7:0] mixed=0;
  wire sync, direct_valid;
  wire [7:0] direct_data;
  twoflop_sync bit_dut(.clk_dst(rd),.rst_n(rst_n),.d_async(level),.q_sync(sync));
  broken_direct_bus torn(.clk_dst(rd),.rst_n(rst_n),.data_async(mixed),
        .valid_async(valid),.data_out(direct_data),.received(direct_valid));

  reg wr_en=0, rd_en=0;
  reg [15:0] wr_data=0;
  reg [3:0] wmask=0, rmask=0;
  wire full, empty;
  wire [15:0] dout;
  gray_async_fifo #(.WIDTH(16),.DEPTH(8),.ABITS(3)) fifo(
      .clk_wr(ws),.clk_rd(rd),.rst_n(rst_n),.wr_en(wr_en),.rd_en(rd_en),
      .wr_data(wr_data),.rd_data(dout),.full(full),.empty(empty),
      .wptr_skew(wmask),.rptr_skew(rmask));

  integer i, torn_count, mask, cfg, writes, reads, full_stops, empty_stops;
  integer ticks, wh, rh;
  reg [15:0] history [0:255];
  reg put, get, wchange, rchange;
  task automatic check_fifo;
    begin
      // Assert and release away from all clock edges. Begin with a blocked
      // read, pause reading until full, run both domains, drain, then idle.
      wr_en=0; rd_en=0; rst_n=0; ws=0; rd=0;
      wmask=mask[3:0]; rmask={wmask[1:0],wmask[3:2]};
      writes=0; reads=0; full_stops=0; empty_stops=0;
      #1;
      if ({full,empty}!==2'b01) $fatal(1,"reset flags");
      rst_n=1; #1;
      for (ticks=1; ticks<=5600; ticks=ticks+1) begin
        wchange=(ticks%wh==0);
        rchange=(ticks%rh==0);
        if ((^{full,empty})===1'bx) $fatal(1,"unknown flag");
        put=wchange && !ws && wr_en && !full;
        get=rchange && !rd && rd_en && !empty;
        if (wchange && !ws && wr_en && full) full_stops=full_stops+1;
        if (rchange && !rd && rd_en && empty) empty_stops=empty_stops+1;
        if (get && reads>=writes) $fatal(1,"phantom read");
        if (put && (writes-reads>=8 || writes>=256)) $fatal(1,"overflow");
        if (get) begin
          if (dout!==history[reads]) $fatal(1,"order expected=%h got=%h",history[reads],dout);
          reads=reads+1;
        end
        if (put) begin
          history[writes]=wr_data;
          writes=writes+1;
        end
        {ws,rd}={ws^wchange,rd^rchange};
        #0.25;
        if ((reads==writes && empty!==1) || (writes-reads==8 && full!==1))
          $fatal(1,"unsafe flag at queue boundary");
        if (wchange && !ws) begin
          wr_en=ticks>32 && writes<256 && ((ticks/wh)%7!=0);
          wr_data=16'h5a00+writes;
        end
        if (rchange && !rd) rd_en=ticks<32 || (ticks>220 && (ticks/rh)%9!=0);
        #0.75;
      end
      if (reads!=256 || writes!=256 || !full_stops || !empty_stops || {full,empty}!==2'b01)
        $fatal(1,"incomplete FIFO check");
      $display("QUEUE cfg=%0d wmask=%h rmask=%h put=%0d get=%0d full_stop=%0d empty_stop=%0d",
               cfg,wmask,rmask,writes,reads,full_stops,empty_stops);
    end
  endtask

  initial begin
    #1; rst_n=0; #1; rst_n=1; #1;
    for (i=0; i<256; i=i+1) begin
      level=~level;
      #1; rd=1; #1;
      if (sync!==~level) $fatal(1,"level appeared early");
      rd=0; #1; rd=1; #1;
      if (sync!==level) $fatal(1,"missing level");
      rd=0; #1;
    end
    $display("LEVEL PASS transitions=256 latency=2");
    // For a 07 -> 08 transition, bit i is old if mask[i] is one.
    torn_count=0; valid=1;
    for (i=0; i<256; i=i+1) begin
      mixed=(8'h07 & i[7:0]) | (8'h08 & ~i[7:0]);
      #1; rd=1; #1;
      if ({direct_valid,direct_data}!=={1'b1,mixed}) $fatal(1,"bad skew setup");
      if (direct_data!=8'h07 && direct_data!=8'h08) torn_count=torn_count+1;
      if (i==7) $display("TORN_EXAMPLE old=07 new=08 mask=07 received=%02h",direct_data);
      rd=0; #1;
    end
    if (torn_count!=224) $fatal(1,"negative control not sensitive");
    $display("TORN PASS masks=256 mixed=224 old_or_new=32");
    valid=0;
    for (cfg=0; cfg<3; cfg=cfg+1) begin
      wh=(cfg==1)?5:3;
      rh=(cfg==0)?5:3;
      for (mask=0; mask<16; mask=mask+1) check_fifo();
    end
    $display("GUARD PASS queue_profiles=48 writes=12288 reads=12288");
    $finish;
  end
endmodule
