`timescale 1ns/1ps
// A small diagnostic only. The full probe checks pins from the first pixel.
module startup;
    reg clk=0;
    reg [2:0] sw=0;
    wire hs,vs;
    wire [2:0] red,green;
    wire [1:0] blue;
    reg [7:0] first;
    vga_top dut(.clk(clk),.sw(sw),.hsync(hs),.vsync(vs),.red(red),.green(green),.blue(blue));
    always #5 clk=~clk;

    initial begin
        repeat (12) begin
            @(negedge clk);
            if ($time==10 || $time==40 || $time==80 || $time==120)
                $display("BOOT ns=%0d x=%0d active=%b col=%h bars=%h colour=%h rgb=%h",
                         $time,dut.x,dut.video_on,dut.patterns.column,dut.patterns.bar_colour,
                         dut.patterns.colour,{red,green,blue});
            if ($time==80) first={red,green,blue};
        end
        if ({red,green,blue}!==8'hff) $fatal(1,"Second pixel");
        if (first!==8'hff) $fatal(1,"FIRST_PIXEL actual=%h expected=ff",first);
        $display("BOOT PASS");
        $finish;
    end
endmodule
