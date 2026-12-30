`timescale 1ns/1ps
// Black-box pin sampling. No hierarchical access to DUT counters, enable, or pattern.
module probe;
    reg clk=0;
    reg [2:0] sw=0;
    wire hs,vs;
    wire [2:0] red,green;
    wire [1:0] blue;
    wire [7:0] rgb={red,green,blue};
    vga_top dut(.clk(clk),.sw(sw),.hsync(hs),.vsync(vs),.red(red),.green(green),.blue(blue));
    always #5 clk=~clk;

    integer f,x,y,sub,tick;
    integer lit,dark,h_low,v_low;
    reg [9:0] previous;
    reg [7:0] expected;
    reg expected_h,expected_v,visible;
    localparam [63:0] BARS=64'hfffc1f1ce3e00300;

    function automatic mark(input integer frame_no,input integer px,input integer row);
        case (frame_no)
            0: mark=(row==0 && ((px>=76 && px<=81) || px==655 || px==656 || px==751 || px==752 || px==799))
                 || (row==1 && px==0) || (row==479 && px==639) || (row==480 && px==0)
                 || (row==489 && px==799) || (row==490 && px==0) || (row==491 && px==799)
                 || (row==492 && px==0) || (row==524 && px==799);
            1: mark=(row==0 && (px==0 || px==80 || px==639 || px==640))
                 || (row==490 && px==0) || (row==524 && px==799);
            2: mark=(row==0 && (px==0 || px==31 || px==32));
            default: mark=0;
        endcase
    endfunction

    initial begin
        // Four system clocks per pixel. One enabled edge fills the coordinate
        // stage before the first active pixel reaches the registered outputs.
        tick=0;
        repeat (7) begin
            @(negedge clk);
            if ({hs,vs,rgb}!==10'h300) $fatal(1,"STARTUP");
        end
        for (f=0;f<3;f=f+1) begin
            lit=0; dark=0; h_low=0; v_low=0;
            for (y=0;y<525;y=y+1) begin
                for (x=0;x<800;x=x+1) begin
                    @(negedge clk);
                    visible=(x<640 && y<480);
                    expected_h=!(x>=656 && x<752);
                    expected_v=!(y>=490 && y<492);
                    if (!visible) expected=0;
                    else case (f)
                        0: expected=BARS[63-(x/80)*8-:8];
                        1: expected=8'hff;
                        2: expected=(((x/32+y/32)%2)==1) ? 8'hff : 8'h00;
                        default: expected=8'hxx;
                    endcase
                    if (mark(f,x,y)) begin
                        $display("TRACE tick=%0d ns=%0d frame=%0d x=%0d y=%0d sw=%0d active=%0b hs=%0b vs=%0b rgb=%02x expected=%02x",
                                 tick,$time,f,x,y,sw,visible,hs,vs,rgb,expected);
                        tick=tick+1;
                    end
                    if ({hs,vs}!=={expected_h,expected_v})
                        $fatal(1,"SYNC frame=%0d x=%0d y=%0d",f,x,y);
                    if (rgb!==expected)
                        $fatal(1,"RGB frame=%0d x=%0d y=%0d actual=%02x expected=%02x",f,x,y,rgb,expected);
                    if (visible) lit=lit+1;
                    else dark=dark+1;
                    if (!hs) h_low=h_low+1;
                    if (!vs) v_low=v_low+1;
                    previous={hs,vs,rgb};
                    // Both changes come after this sample and away from the active edge.
                    if (f==0 && y==0 && x==78) sw=5;
                    if (f==0 && y==492 && x==0) sw=3;
                    for (sub=1;sub<=3;sub=sub+1) begin
                        @(negedge clk);
                        if ({hs,vs,rgb}!==previous)
                            $fatal(1,"CHANGED frame=%0d x=%0d y=%0d sub=%0d",f,x,y,sub);
                    end
                end
            end
            $display("FRAME n=%0d active=%0d blank=%0d hs_low=%0d vs_low=%0d",f,lit,dark,h_low,v_low);
            if (lit!=307200 || dark!=112800 || h_low!=50400 || v_low!=1600)
                $fatal(1,"COUNTS frame=%0d",f);
        end
        $display("PROBE PASS frames=%0d slots=%0d stability=%0d trace=%0d",f,f*420000,f*420000*3,tick);
        $finish;
    end
endmodule
