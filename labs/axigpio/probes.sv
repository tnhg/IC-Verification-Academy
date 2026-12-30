`timescale 1ns/1ps
// Independent fixed-latency checks for this specific AXI4-Lite peripheral.
// Drive on falling edges, check each requested transfer on the rising edge,
// sample state 1 ns later, after the DUT's nonblocking assignments have run.
module probes;
    logic clk = 0, rst_n = 0;
    always #5 clk = ~clk;

    logic [11:0] awaddr, araddr;
    logic [31:0] wdata;
    logic [3:0] strb;
    logic awvalid, wvalid, bready, arvalid, rready;
    wire awready, wready, bvalid, arready, rvalid;
    wire [1:0] bresp, rresp;
    wire [31:0] rdata, gpio, oe;
    wire irq, timer_irq, gpio_irq, pwm;

    axi4l_gpio_timer #(.ADDR_WIDTH(12), .GPIO_WIDTH(32)) dut (
        .aclk(clk), .aresetn(rst_n),
        .s_axi_awaddr(awaddr), .s_axi_awprot(3'b0),
        .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(strb),
        .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bvalid(bvalid), .s_axi_bready(bready), .s_axi_bresp(bresp),
        .s_axi_araddr(araddr), .s_axi_arprot(3'b0),
        .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp),
        .gpio_in(32'b0), .gpio_out(gpio), .gpio_oe(oe), .timer_pwm(pwm),
        .gpio_irq(gpio_irq), .timer_irq(timer_irq), .irq(irq)
    );
    localparam [4:0] AW=16, W=8, B=4, AR=2, R=1, IDLE=0;
    localparam [11:0] OUT=12'h004, DIR=12'h00c, CTRL=12'h030,
                      LOAD=12'h038, CMP=12'h040, STS=12'h044, EN=12'h048;
    localparam [1:0] OK=0, ERR=2;
    integer tick = -1;

    task automatic reset;
        @(negedge clk);
        rst_n = 0;
        {awvalid,wvalid,bready,arvalid,rready} = IDLE;
        repeat (2) @(posedge clk);
        #1;
        if ({bvalid,rvalid,gpio,oe,irq} !== 67'b0) $fatal(1, "RESET_STATE");
        rst_n = 1;
    endtask

    task automatic beat(input [4:0] action, input [11:0] addr,
                        input [31:0] data, input [3:0] mask);
        @(negedge clk);
        {awvalid,wvalid,bready,arvalid,rready} = action;
        awaddr = addr;
        araddr = addr;
        wdata = data;
        strb = mask;
        @(posedge clk);
        if ((action & {awready,wready,bvalid,arready,rvalid}) !== action)
            $fatal(1,"MISSED_TRANSFER requested=%05b", action);
        #1;
        if (tick >= 0) begin
            // Count is diagnostic only. All verdicts use bus signals or pins.
            $display("TRACE tick=%0d aw=%b w=%b b=%b ar=%b r=%b addr=%03h data=%08h strb=%h count=%0d irq=%b rv=%b rd=%08h",
                     tick,awvalid,wvalid,bready,arvalid,rready,addr,data,mask,
                     dut.u_timer.rd_count,irq,rvalid,rdata);
            tick = tick + 1;
        end
    endtask

    task automatic responses(input bit bv, input [1:0] br, input bit rv,
                             input [1:0] rr, input [31:0] rd);
        if (bvalid !== bv || (bv && bresp !== br)) $fatal(1,"B_RESPONSE");
        if (rvalid !== rv || (rv && (rresp !== rr || rdata !== rd)))
            $fatal(1,"R_RESPONSE expected=%h actual=%h",rd,rdata);
    endtask

    task automatic write(input [11:0] addr,input [31:0] data,input [1:0] resp);
        beat(AW|W,addr,data,15);
        responses(1,resp,0,OK,0);
        beat(B,0,0,0);
        responses(0,OK,0,OK,0);
    endtask

    task automatic read(input [11:0] addr,input [31:0] data,input [1:0] resp);
        beat(AR,addr,0,0);
        responses(0,OK,1,resp,data);
        beat(R,0,0,0);
        responses(0,OK,0,OK,0);
    endtask

    // 3 arrival orders x 16 masks. Poison the inactive bus after each half
    // transfer so a forgotten latch cannot hide behind stable driver inputs.
    task automatic lanes;
        integer order, mask, i;
        reg [31:0] model, payload;
        model = 32'h1234_5678;
        write(OUT,model,OK);
        for (order=0; order<3; order=order+1) begin
            for (mask=0; mask<16; mask=mask+1) begin
                payload = model ^ 32'ha53c_f069;
                if (order == 0) beat(AW|W,OUT,payload,mask[3:0]);
                else begin
                    if (order == 1) beat(AW,OUT,~payload,~mask[3:0]);
                    else beat(W,DIR,payload,mask[3:0]);
                    responses(0,OK,0,OK,0);
                    beat(IDLE,DIR,~payload,~mask[3:0]);
                    responses(0,OK,0,OK,0);
                    if (gpio !== model || oe !== 0) $fatal(1,"PREMATURE_WRITE");
                    if (order == 1) beat(W,DIR,payload,mask[3:0]);
                    else beat(AW,OUT,~payload,~mask[3:0]);
                end
                for (i=0; i<4; i=i+1)
                    if (mask[i]) model[8*i+:8] = payload[8*i+:8];
                if (gpio !== model || oe !== 0)
                    $fatal(1,"LANE_ERROR order=%0d mask=%h",order,mask[3:0]);
                responses(1,OK,0,OK,0);
                beat(AR,OUT,0,0);
                responses(1,OK,1,OK,model);
                repeat (2) begin
                    beat(IDLE,DIR,0,0);
                    responses(1,OK,1,OK,model);
                end
                beat(R,0,0,0);
                responses(1,OK,0,OK,0);
                beat(B,0,0,0);
                responses(0,OK,0,OK,0);
            end
            $display("LANES order=%0d masks=16 out=%08h",order,gpio);
        end
        $display("LANES PASS combinations=48 gpio_width=32");
    endtask

    // Discard both kinds of half writes, then attempt two writes which
    // would corrupt the output if the decoder dropped the high or low bits.
    task automatic recover;
        beat(AW,DIR,0,0);
        reset();
        beat(W,0,32'hffff_ffff,15);
        responses(0,OK,0,OK,0);
        reset();
        beat(AW,OUT,0,0);
        responses(0,OK,0,OK,0);
        beat(W,0,32'h71b2_c498,15);
        responses(1,OK,0,OK,0);
        beat(B,0,0,0);
        write(12'h104,32'hdead_beef,ERR);
        write(12'h005,32'h1234_5678,ERR);
        read(12'h104,0,ERR);
        read(12'h005,0,ERR);
        read(OUT,32'h71b2_c498,OK);
        read(DIR,0,OK);
        if (gpio !== 32'h71b2_c498 || oe !== 0) $fatal(1,"DECODE_ALIAS");
        $display("RECOVER PASS half_resets=2 slverr=4 out=%08h",gpio);
    endtask

    // Make overflow a one-shot event. A lost flag cannot be masked by a
    // fresh overflow during readback. Only status bit 0 can be asserted.
    task automatic collision;
        reg at_event, timer_at_event;
        reg [31:0] observed;
        write(LOAD,2,OK);
        write(CMP,15,OK);
        write(EN,1,OK);
        tick = 0;
        beat(AW|W,CTRL,32'h29,15);   // 0: soft load, timer and IRQ enabled
        responses(1,OK,0,OK,0);
        if (irq !== 0) $fatal(1,"EARLY_IRQ_START");
        beat(B,0,0,0);              // 1: 2 -> 1
        responses(0,OK,0,OK,0);
        if (irq !== 0) $fatal(1,"EARLY_IRQ_FIRST");
        beat(AW,STS,0,0);           // 2: 1 -> 0, latch status address
        responses(0,OK,0,OK,0);
        if (irq !== 0) $fatal(1,"EARLY_IRQ_SECOND");
        beat(W,0,1,1);              // 3: expire and W1C on the same edge
        responses(1,OK,0,OK,0);
        at_event = irq;
        timer_at_event = timer_irq;
        beat(B|AR,STS,0,0);         // 4: collect write response and query status
        observed = rdata;
        if (bvalid !== 0 || rvalid !== 1 || rresp !== OK || gpio_irq !== 0)
            $fatal(1,"READ_PROTOCOL");
        if ({at_event,timer_at_event,irq,timer_irq,observed} !== {4'b1111,32'd1})
            $fatal(1,"W1C_COLLISION tick=3 expected_irq=1 got_irq=%b expected_sts=00000001 got_sts=%08h",
                   at_event,observed);
        beat(R,0,0,0);
        responses(0,OK,0,OK,0);
        beat(AW|W,STS,1,1);         // 6: no new event, now the clear must win
        responses(1,OK,0,OK,0);
        if (irq !== 0 || timer_irq !== 0) $fatal(1,"CLEAR_MISSED");
        beat(B|AR,STS,0,0);
        responses(0,OK,1,OK,0);
        beat(R,0,0,0);
        responses(0,OK,0,OK,0);
        tick = -1;
        read(CTRL,8,OK);
        $display("COLLISION PASS irq_at_event=1 status=00000001 delayed_clear=00000000");
    endtask

    initial begin
        reset();
        if ($test$plusargs("lanes")) lanes();
        else if ($test$plusargs("recover")) recover();
        else if ($test$plusargs("collision")) collision();
        else $fatal(1,"NO_TEST_SELECTED");
        $finish;
    end
    initial #100000 $fatal(1,"TIMEOUT");
endmodule
