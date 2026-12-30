`timescale 1ns/1ps
// Override the serial pin only at the three raw clocks that will reach
// the centre-sample window after the two input synchroniser stages.
module samples #(parameter integer OS=16);
    localparam integer STEP=64/OS;
    localparam integer END_CLOCK=10*64+32+2*STEP;
    reg clk=0, rst_n=0, rx=1, rx_rd=0;
    always #5 clk=!clk;
    wire [7:0] rx_data;
    wire rx_valid, frame_err, parity_err, noise_err, break_det, overrun_err, rx_busy;
    uart_rx #(.CLK_FREQ(100000000),.BAUD_RATE(1562500),.PARITY(2),.OVERSAMPLE(OS)) dut (.*);

    integer file_id,word_id,target,mask,c,a,ones,rows=0,n_noisy=0,n_changed=0;
    reg [7:0] tx,want;
    reg [10:0] symbols;
    reg [2:0] taken;
    reg bit_value,expect_frame,expect_parity,expect_noise;
    initial begin
        file_id=$fopen("samples.txt","w");
        if (!file_id) $fatal(1,"No sample file");
        for (word_id=0;word_id<2;word_id=word_id+1)
        for (target=1;target<=10;target=target+1)
        for (mask=0;mask<8;mask=mask+1) begin
            tx=word_id ? 8'h4f : 8'h96;
            symbols={1'b1,^tx,tx,1'b0};
            ones=0;
            for (a=0;a<3;a=a+1) ones=ones+mask[a];
            bit_value=ones>=2;
            expect_noise=(ones>0 && ones<3);
            want=tx;
            if (target<=8) want[target-1]=bit_value;
            expect_frame=target==10 && !bit_value;
            expect_parity=(^want)!=(target==9 ? bit_value : (^tx));

            @(negedge clk); rst_n=0; rx=1; taken=3'bxxx;
            for (c=0;c<=END_CLOCK;c=c+1) begin
                @(negedge clk);
                rst_n=1; rx=symbols[c/64];
                for (a=0;a<3;a=a+1)
                    if (c==64*target+30+a*STEP) rx=mask[2-a];
                @(posedge clk);
                for (a=0;a<3;a=a+1)
                    if (c==64*target+32+a*STEP) taken[2-a]=dut.rx_sync;
                if (c==64*target+32+2*STEP && (dut.sample_pt!==1 || taken!==mask[2:0] || dut.vote!==bit_value))
                    $fatal(1,"Missing triplet row=%0d",rows);
                #1;
                if (c<END_CLOCK && rx_valid!==0) $fatal(1,"Early result row=%0d",rows);
            end
            if ({rx_valid,rx_data,noise_err,parity_err,frame_err,break_det,overrun_err}!==
                {1'b1,want,expect_noise,expect_parity,expect_frame,2'b00})
                $fatal(1,"Bad output row=%0d expected=%02x received=%02x",rows,want,rx_data);
            $fdisplay(file_id,"%0d %02x %0d %03b %02x %b %b %b",OS,tx,target,taken,rx_data,noise_err,parity_err,frame_err);
            rows=rows+1;
            if (noise_err) n_noisy=n_noisy+1;
            if (rx_data!=tx) n_changed=n_changed+1;
        end
        $fclose(file_id);
        if (rows!=160 || n_noisy!=120 || n_changed!=64) $fatal(1,"Missing cases");
        $display("SAMPLES PASS os=%0d rows=%0d noisy=%0d changed_data=%0d",OS,rows,n_noisy,n_changed);
        $finish;
    end
    initial #1300000 $fatal(1,"Timeout");
endmodule
