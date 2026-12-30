`timescale 1ns/1ps
// Forty known words on a clean line, then every single hit and unordered
// pair of distinct half-bit hits in that block. Hit 79 lands after en falls.
module sweep;
    reg clk=0,rst_n=0,en=0,flip=0;
    always #5 clk=!clk;
    wire hb_tx,rx_bit,rx_valid,rx_viol,locked;
    wire [31:0] err_cnt,bit_cnt,viol_cnt,tx_bit_cnt;
    wire hb_rx=hb_tx^flip;
    link_top dut(.*);
    localparam [0:39] PAYLOAD=40'b0000100011000010011100101010110000110111;
    integer file_id,a,b,c,index,checked,changes,illegal,errors,rows=0,total_changes=0,total_illegal=0;
    reg [0:39] observed;
    reg previous,bit0,bit1,want_valid;
    initial begin
        file_id=$fopen("sweep.txt","w");
        if (!file_id) $fatal(1,"Cannot record sweep");
        // (-1,-1) is clean, (-1,b) is a single hit, (a,b) is a double.
        for (a=-1;a<79;a=a+1)
        for (b=(a<0 ? -1 : a+1);b<80;b=b+1) begin
            @(negedge clk); rst_n=0; en=0; flip=0;
            checked=0;changes=0;illegal=0;errors=0;previous=0;
            for (c=0;c<=81;c=c+1) begin
                @(negedge clk); rst_n=1;
                en=c<80;
                flip=c>0 && (c-1==a || c-1==b);
                want_valid=c>0 && !c[0];
                if (c>=3 && c[0]) begin
                    index=(c-3)/2;
                    if (index>=9) begin
                        checked=checked+1;
                        if (observed[index]!=(observed[index-9]^observed[index-5])) errors=errors+1;
                    end
                    if (previous) illegal=illegal+1;
                end
                @(posedge clk); #1;
                if (c<80 && hb_tx!==(PAYLOAD[c/2]^c[0])) $fatal(1,"Wrong TX row=%0d c=%0d",rows,c);
                if (rx_valid!==want_valid || bit_cnt!==checked || err_cnt!==errors ||
                    viol_cnt!==illegal || locked!==(c>=19) || tx_bit_cnt!==(c<80 ? c/2+1 : 40))
                    $fatal(1,"Wrong count row=%0d c=%0d",rows,c);
                previous=0;
                if (want_valid) begin
                    index=c/2-1;
                    bit0=(2*index==a || 2*index==b);
                    bit1=(2*index+1==a || 2*index+1==b);
                    observed[index]=PAYLOAD[index]^bit0;
                    previous=bit0^bit1;
                    if (bit0) changes=changes+1;
                    if (rx_bit!==observed[index] || rx_viol!==previous)
                        $fatal(1,"Bad payload/violation row=%0d bit=%0d",rows,index);
                end else if (rx_viol!==0) $fatal(1,"Spurious violation");
            end
            if (checked!=31 || tx_bit_cnt!==40) $fatal(1,"Incomplete block");
            $fdisplay(file_id,"%0d %0d %0d %0d %0d %0d",a,b,changes,viol_cnt,err_cnt,bit_cnt);
            rows=rows+1;
            total_changes=total_changes+changes;
            total_illegal=total_illegal+illegal;
        end
        $fclose(file_id);
        if (rows!=3241 || total_changes!=3200 || total_illegal!=6320) $fatal(1,"Bad population");
        $display("SWEEP PASS rows=%0d words=%0d changed=%0d illegal=%0d",rows,rows*40,total_changes,total_illegal);
        $finish;
    end
    initial #3200000 $fatal(1,"Timeout");
endmodule
