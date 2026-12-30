`timescale 1ns/1ps
// Read a held word just before, on, or just after the next publication.
// Fourth run never reads until both frames have arrived.
module host;
    reg clk=0, rst_n=0, rx=1, rx_rd=0;
    always #5 clk=!clk;
    wire [7:0] rx_data;
    wire rx_valid, frame_err, parity_err, noise_err, break_det, overrun_err, rx_busy;
    uart_rx #(.CLK_FREQ(100000000),.BAUD_RATE(1562500),.PARITY(2),.OVERSAMPLE(16)) dut (.*);

    localparam [10:0] FIRST ={1'b1,1'b0,8'h5a,1'b0};
    localparam [10:0] SECOND={1'b1,1'b0,8'ha4,1'b0};  // intentional parity error
    localparam integer DONE=704+680;
    integer mode,c,rd_cycle;
    reg want_valid,want_overrun,want_parity;
    reg [7:0] want_data;
    initial begin
        for (mode=0;mode<4;mode=mode+1) begin
            @(negedge clk);
            rst_n=0; rx=1; rx_rd=0;
            rd_cycle=mode==3 ? -1 : DONE+mode-1;
            for (c=0;c<=DONE+3;c=c+1) begin
                @(negedge clk);
                rst_n=1;
                rx=c<704 ? FIRST[c/64] : SECOND[(c-704)/64];
                rx_rd=c==rd_cycle || c==DONE+3;
                @(posedge clk);
                #1;
                want_valid=c>=680 && c!=DONE+3 && !(mode==0 && c==DONE-1) && !(mode==2 && c>DONE);
                want_data=c<680 ? 0 : (c<DONE || mode>=2 ? 8'h5a : 8'ha4);
                want_parity=c>=DONE && mode<2;
                want_overrun=c>=DONE && (mode==2 ? c==DONE : mode==3 && c<DONE+3);
                if ({rx_valid,rx_data,overrun_err,parity_err,frame_err,noise_err,break_det}!==
                    {want_valid,want_data,want_overrun,want_parity,3'b000})
                    $fatal(1,"Host mismatch mode=%0d cycle=%0d valid=%b data=%02x overrun=%b parity=%b",
                        mode,c,rx_valid,rx_data,overrun_err,parity_err);
                if (c>=DONE-1)
                    $display("HOST mode=%0d cycle=%0d rd=%b valid=%b data=%02x overrun=%b parity=%b",
                        mode,c,rx_rd,rx_valid,rx_data,overrun_err,parity_err);
            end
        end
        $display("HOST PASS scenarios=%0d frames=%0d",mode,2*mode);
        $finish;
    end
    initial #70000 $fatal(1,"Timeout");
endmodule
