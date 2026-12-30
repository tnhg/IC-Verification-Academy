`timescale 1ns/1ps
// Independent pin-level scoreboard. Diagnostic taps never drive the oracle.
// Both clocks change together in one blocking assignment on coincident edges.
// The driver changes inputs 0.1 ns after source falling edges only.
module probe;
  reg s=0, d=0, rst_n=1, send=0;
  reg [7:0] din=0;
  wire busy, recv;
  wire [7:0] dout;
  req_ack_sync dut(.clk_src(s), .clk_dst(d), .rst_n(rst_n), .send(send),
                   .data_in(din), .busy(busy), .received(recv), .data_out(dout));

  integer sp, dp, first_d, count, t, tick, issued, delivered, due, release_at;
  integer bad_busy, active, collisions, trace;
  reg [7:0] wanted, previous;
  reg su, du, sd, dd, expected_recv;
  reg [7:0] edge_name;
  // A level launched *on* a coincident edge cannot be seen on that edge.
  // Two positive edges for the synchronizer, then a third for the receiver.
  function automatic integer third(input integer launch, period, origin);
    third = launch < origin ? origin + 2*period :
            origin + ((launch-origin)/period + 3)*period;
  endfunction

  task automatic report(input [39:0] label);
    $display("%s tick=%0d ns=%0d edge=%s send=%b din=%02h busy=%b req=%b q1=%b q2=%b hold=%02h recv=%b dout=%02h ack=%b a1=%b a2=%b",
      label,tick,t,edge_name,send,din,busy,dut.req,dut.u_req_sync.stage1,
      dut.req_sync,dut.data_hold,recv,dout,dut.ack,dut.u_ack_sync.stage1,dut.ack_sync);
  endtask

  initial begin
    if (!$value$plusargs("sp=%d",sp) || !$value$plusargs("dp=%d",dp) ||
        !$value$plusargs("phase=%d",first_d) || !$value$plusargs("words=%d",count))
        $fatal(1,"configuration");
    if (sp<2 || dp<2 || sp%2 || dp%2 || first_d<1 || first_d>dp ||
        count<1 || count>256) $fatal(1,"clock or word range");
    trace=$test$plusargs("trace");
    tick=0; issued=0; delivered=0; bad_busy=0; active=0; collisions=0;
    due=-1; release_at=-1; previous=0; expected_recv=0;
    for (t=0; t<200+count*8*(sp+dp); t=t+1) begin
      su=(t%sp==sp/2);
      sd=(t>0 && t%sp==0);
      du=(t>=first_d && (t-first_d)%dp==0);
      dd=(t>=first_d+dp/2 && (t-first_d-dp/2)%dp==0);
      edge_name=su ? (du ? "B" : "S") : "D";
      if (su && send) begin
        if (busy!==0 || delivered!=issued) $fatal(1,"overlap before delivery");
        // The driver consults the pins, even in the mutated DUT.
        // A transaction starts only when the pin-level handshake occurs.
        active=1;
        wanted=din;
        issued=issued+1;
        due=third(t,dp,first_d);
        release_at=third(third(third(due,sp,sp/2),dp,first_d),sp,sp/2);
      end
      if (active && (su || du) && trace) report("TRACE");
      {s,d}={s^(su||sd),d^(du||dd)};
      #0.1; // sample the settled post-NBA state
      if (!rst_n && {busy,recv,dout}!==10'b0) $fatal(1,"reset outputs");
      if (active && (su || du)) begin
        if (su && du) collisions=collisions+1;
        if (trace) report("AFTER");
        if (busy!==(t<release_at) && !bad_busy) begin
          // Continue after the first protocol error to expose lost data.
          bad_busy=1;
          $display("FLAG EARLY_IDLE tick=%0d ns=%0d expected=%0d busy=%b",tick,t,t<release_at,busy);
        end
        if (du) expected_recv=(t==due);
        if (recv!==expected_recv)
          $fatal(1,"DELIVERY tick=%0d ns=%0d word=%02h expected=%b recv=%b accepted=%0d delivered=%0d",
                 tick,t,wanted,expected_recv,recv,issued,delivered);
        if (du && recv) begin
          if (issued!=delivered+1 || dout!==wanted) $fatal(1,"unexpected or corrupt word");
          previous=wanted;
          delivered=delivered+1;
        end
        if (dout!==previous) $fatal(1,"unstable data output");
        if (t==release_at && issued==count) begin
          if (delivered!=count || bad_busy || busy!==0)
            $fatal(1,"unclean completion");
          $display("PROBE PASS sp=%0d dp=%0d phase=%0d words=%0d received=%0d collisions=%0d ticks=%0d ns=%0d",
                   sp,dp,first_d,issued,delivered,collisions,tick+1,t);
          $finish;
        end
        tick=tick+1;
      end
      if (sd) begin
        send=rst_n && issued<count && !busy;
        din=send ? (8'ha1 + 17*issued) : 0;
      end
      #0.4;
      if (t==0) rst_n=0;
      if (t==11) rst_n=1;
      #0.5;
    end
    $fatal(1,"watchdog");
  end
endmodule
