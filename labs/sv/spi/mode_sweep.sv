// A black-box scoreboard in addition to the two original testbenches.
// Compare MOSI at sampling edges against the stimulus AND check the RX strobe.
`timescale 1ns/1ps
module spi_checker #(parameter integer MODE=0)(output logic done);
    localparam CPOL = (MODE >= 2);
    localparam CPHA = (MODE % 2);
    logic clk = 0, rst_n = 0, valid = 0;
    logic [7:0] tx;
    wire ready, rx_valid, sclk, mosi;
    wire [7:0] rx;
    integer samples = 0, edges = 0, replies = 0;
    bit active = 0;
    always #5 clk = !clk;

    SPI_Master #(.SPI_MODE(MODE), .CLKS_PER_HALF_BIT(4)) dut (
        .i_Clk(clk), .i_Rst_L(rst_n), .i_TX_Byte(tx), .i_TX_DV(valid),
        .o_TX_Ready(ready), .o_RX_DV(rx_valid), .o_RX_Byte(rx),
        .o_SPI_Clk(sclk), .o_SPI_MOSI(mosi), .i_SPI_MISO(mosi)
    );

    always @(sclk) if (active) begin
        edges++;
        if ((sclk != CPOL) == (CPHA == 0)) begin
            if (mosi !== tx[7-samples])
                $fatal(1,"mode %0d bit %0d mismatch tx=%h",MODE,samples,tx);
            samples++;
        end
    end
    always @(negedge clk) if (rst_n && rx_valid) begin
        if (!active || rx !== tx) $fatal(1, "mode %0d expected=%h actual=%h",MODE,tx,rx);
        replies++;
    end

    initial begin
        done = 0;
        repeat(4) @(negedge clk);
        rst_n = 1;
        repeat(4) @(negedge clk);
        for (int word=0; word<256; word++) begin
            if (ready !== 1 || sclk !== CPOL) $fatal(1, "idle error");
            samples = 0; edges = 0; replies = 0;
            active = 1; tx = word[7:0]; valid = 1;
            @(negedge clk);
            valid = 0;
            wait (ready === 1);
            repeat(2) @(negedge clk);
            #1;
            active = 0;
            if (samples != 8 || edges != 16 || replies != 1 || sclk !== CPOL)
                $fatal(1, "bad frame samples=%0d edges=%0d replies=%0d",samples,edges,replies);
        end
        $display("MODE %0d PASS bytes=256", MODE);
        done = 1;
    end
endmodule

module mode_sweep;
    wire [3:0] done;
    for (genvar m = 0; m < 4; m++) begin : modes
        spi_checker #(.MODE(m)) check_mode(done[m]);
    end
    initial begin
        wait (&done);
        $display("SWEEP PASS 1024");
        $finish;
    end
    initial #500000 $fatal(1, "watchdog");
endmodule
