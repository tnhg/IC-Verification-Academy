`timescale 1ns/1ps
// 8E1, 100 MHz clock, 64 clocks/bit. No stimulus depends on the DUT.
module timeline;
    reg clk=0, rst_n=0, rx=1, rx_rd=0;
    always #5 clk=!clk;
    wire [7:0] rx_data;
    wire rx_valid, frame_err, parity_err, noise_err, break_det, overrun_err, rx_busy;
    uart_rx #(.CLK_FREQ(100000000),.BAUD_RATE(1562500),.PARITY(2),.OVERSAMPLE(16)) dut (.*);

    localparam [10:0] FRAME={1'b1,1'b0,8'h96,1'b0};
    integer c, tick, phase, samples=0, decisions=0;
    reg [2:0] triple;
    initial begin
        repeat (3) @(posedge clk);
        for (c=0; c<=684; c=c+1) begin
            @(negedge clk);
            rst_n=1;
            tick=c/64;
            phase=c%64;
            // The two synchroniser stages delay this one-clock pulse by 2 clocks.
            rx=FRAME[tick] ^ (c==290);
            rx_rd=c==684;
            @(posedge clk);
            if (c==290)
                $display("PULSE cycle=%0d tick=%0d wire=%b synced=%b",c,tick,rx,dut.rx_sync);
            if (phase==32 || phase==36 || phase==40) begin
                if (dut.tick!==1 || dut.os_cnt!==(phase/4-1) || dut.rx_sync!== (FRAME[tick] ^ (c==292)))
                    $fatal(1,"Unexpected sample position cycle=%0d",c);
                triple={triple[1:0],dut.rx_sync};
                samples=samples+1;
                $display("SAMPLE tick=%0d cycle=%0d os=%0d wire=%b synced=%b",tick,c,dut.os_cnt,rx,dut.rx_sync);
            end
            if (phase==40) begin
                if (dut.sample_pt!==1 || {dut.s0,dut.s1,dut.rx_sync}!==triple)
                    $fatal(1,"Sample history changed tick=%0d",tick);
                decisions=decisions+1;
                $display("DECIDE tick=%0d cycle=%0d samples=%03b vote=%b noisy=%b",tick,c,triple,dut.vote,dut.noisy);
            end
            #1;
            if (phase==40)
                $display("AFTER tick=%0d cycle=%0d shift=%02x acc=%b par=%b valid=%b data=%02x noise=%b error=%b frame=%b brk=%b overrun=%b",
                    tick,c,dut.shift_reg,dut.noise_acc,dut.par_bit,rx_valid,rx_data,noise_err,
                    parity_err,frame_err,break_det,overrun_err);
            if (c<680 && {rx_valid,rx_data,noise_err,parity_err,frame_err,break_det,overrun_err}!==0)
                $fatal(1,"Early publish cycle=%0d",c);
            // Check the public result, not an intermediate shift-register value.
            if (c>=680 && c<684 && {rx_valid,rx_data,noise_err,parity_err,frame_err,break_det,overrun_err}
                    !== {1'b1,8'h96,5'b10000})
                $fatal(1,"WORD_MISMATCH cycle=%0d expected=96 got=%02x parity_err=%b noise=%b",c,rx_data,parity_err,noise_err);
        end
        if ({rx_busy,rx_valid,overrun_err}!==0 || samples!=33 || decisions!=11)
            $fatal(1,"Read or accounting error");
        $display("READ cycle=684 rd=%b valid=%b busy=%b",rx_rd,rx_valid,rx_busy);
        $display("TIMELINE PASS samples=%0d symbols=%0d data=%02x",samples,decisions,rx_data);
        $finish;
    end
    initial #10000 $fatal(1,"Timeout");
endmodule
