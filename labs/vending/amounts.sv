`timescale 1ns/1ps
`default_nettype none
// Independent reconstruction from decimal digits and denominations.
module amounts;
    reg [15:0] x;
    wire [19:0] bcd;
    wire [15:0] c50,c10,c5,c1;
    integer i,j,n;
    bcd_converter digits(x,bcd);
    change_calculator change(x,c50,c10,c5,c1);
    initial begin
        for(i=0;i<65536;i=i+1) begin
            x=i;
            #1;
            n=0;
            for(j=4;j>=0;j=j-1) begin
                if (bcd[j*4 +: 4]>9) $fatal(1,"Bad decimal digit %0d",i);
                n=10*n+bcd[j*4 +: 4];
            end
            if (n!==i) $fatal(1,"Display mismatch %0d",i);
            if (c1>=5 || c5>=2 || c10>=5 || 50*c50+10*c10+5*c5+c1!==i)
                $fatal(1,"Change mismatch %0d",i);
        end
        $display("AMOUNTS PASS values=65536 bcd=65536 change=65536");
        $finish;
    end
    initial #70000 $fatal(1,"Timeout");
endmodule
`default_nettype wire
