`timescale 1ns/1ps
// Standalone encoder + decoder. Drive din to its opposite after the first
// half so the encoder must keep the accepted payload across the pause.
module pairs;
    reg clk=0,rst_n=0,send=0,receive_en=0,din=0,flip=0;
    always #5 clk=!clk;
    wire tx,phase,request,data,valid,viol;
    wire rx=tx^flip;
    manchester_enc enc(clk,rst_n,send,din,tx,phase,request);
    manchester_dec dec(clk,rst_n,receive_en,rx,data,valid,viol);

    integer file_id,v,gap,mask,t,rows=0,changed=0,illegal=0;
    reg [1:0] input_pair,output_pair;
    initial begin
        file_id=$fopen("pairs.txt","w");
        if (!file_id) $fatal(1,"Cannot record pairs");
        for (v=0;v<2;v=v+1)
        for (gap=0;gap<4;gap=gap+1)
        for (mask=0;mask<4;mask=mask+1) begin
            @(negedge clk); rst_n=0; send=0; receive_en=0; flip=0;
            for (t=0;t<=gap+3;t=t+1) begin
                @(negedge clk);
                rst_n=1;
                send=(t==0 || t==gap+1);
                din=t==0 ? v[0] : !v[0];
                receive_en=(t==1 || t==gap+2);
                flip=t==1 ? mask[1] : (t==gap+2 ? mask[0] : 0);
                @(posedge clk);
                if (request!==(t==0)) $fatal(1,"Bit request row=%0d t=%0d",rows,t);
                if (t==1) begin
                    input_pair[1]=tx;
                    output_pair[1]=rx;
                end
                if (t==gap+2) begin
                    input_pair[0]=tx;
                    output_pair[0]=rx;
                end
                #1;
                if (phase!==(t<=gap) || tx!==(t<=gap ? v[0] : !v[0]))
                    $fatal(1,"Wrong encoder level row=%0d t=%0d",rows,t);
                if (valid!==(t==gap+2) || viol!==((t==gap+2) && (mask==1 || mask==2)))
                    $fatal(1,"Wrong decoder status row=%0d t=%0d",rows,t);
                if (valid) begin
                    if (data!==(v[0]^mask[1])) $fatal(1,"Wrong decoded payload row=%0d",rows);
                    $fdisplay(file_id,"%b %0d %02b %02b %02b %b %b %0d",v[0],gap,mask[1:0],input_pair,output_pair,data,viol,t);
                    rows=rows+1;
                    if (data!=v[0]) changed=changed+1;
                    if (viol) illegal=illegal+1;
                end
            end
        end
        $fclose(file_id);
        if (rows!=32 || changed!=16 || illegal!=16) $fatal(1,"Incomplete pair sweep");
        $display("PAIRS PASS rows=%0d changed=%0d illegal=%0d",rows,changed,illegal);
        $finish;
    end
    initial #4000 $fatal(1,"Timeout");
endmodule
