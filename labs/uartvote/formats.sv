`timescale 1ns/1ps
// Two receivers observe the same pins. The source enumerates data, P, and stop.
// Check both flag polarities without using any internal signal as a trigger.
module formats;
    reg clk=0, rst_n=0, rx=1, rx_rd=0;
    always #5 clk=!clk;
    wire [7:0] data [1:2];
    wire [1:2] valid, parity, noise, frame, brk, overrun, busy;
    genvar i;
    generate for (i=1; i<=2; i=i+1) begin : channel
        uart_rx #(.CLK_FREQ(100000000),.BAUD_RATE(1562500),.PARITY(i),.OVERSAMPLE(16)) dut (
            .clk(clk),.rst_n(rst_n),.rx(rx),.rx_rd(rx_rd),.rx_data(data[i]),.rx_valid(valid[i]),
            .frame_err(frame[i]),.parity_err(parity[i]),.noise_err(noise[i]),
            .break_det(brk[i]),.overrun_err(overrun[i]),.rx_busy(busy[i]));
    end endgenerate

    integer row,c,accepted=0,errors=0,stops=0,breaks=0;
    reg [10:0] word;
    initial begin
        for (row=0; row<1024; row=row+1) begin
            @(negedge clk);
            rst_n=0; rx=1; rx_rd=0;
            word={row[9:0],1'b0};
            for (c=0;c<=682;c=c+1) begin
                @(negedge clk);
                rst_n=1; rx=word[c/64]; rx_rd=(c==682);
                @(posedge clk); #1;
                if (c<680 && {valid,frame,parity,noise,brk,overrun}!==0)
                    $fatal(1,"Unexpected early word row=%0d cycle=%0d",row,c);
                if (c==680 || c==681) begin
                    if (valid!==2'b11 || data[1]!==row[7:0] || data[2]!==row[7:0] ||
                        parity[1]!==!(^row[8:0]) || parity[2]!==( ^row[8:0]) ||
                        frame!=={2{!row[9]}} || brk!=={2{row==0}} || {noise,overrun}!==0)
                        $fatal(1,"Wrong delivery row=%0d data=%h/%h flags=%b%b%b",row,data[1],data[2],frame,parity,brk);
                    if (c==680) begin
                        accepted=accepted+2;
                        errors=errors+parity[1]+parity[2];
                        stops=stops+frame[1]+frame[2];
                        breaks=breaks+brk[1]+brk[2];
                    end
                end
                if (c==682 && {valid,overrun}!==0) $fatal(1,"Read failed row=%0d",row);
            end
        end
        if (accepted!=2048 || errors!=1024 || stops!=1024 || breaks!=2) $fatal(1,"Incomplete format cross");
        $display("FORMATS PASS frames=%0d observations=%0d parity_flags=%0d frame_flags=%0d break_flags=%0d",
            row,accepted,errors,stops,breaks);
        $finish;
    end
    initial #8000000 $fatal(1,"Timeout");
endmodule
