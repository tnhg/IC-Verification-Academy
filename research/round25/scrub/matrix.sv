// Separate positive-only regression for the external write arbiter.
module matrix;
    timeunit 1ns;
    timeprecision 1ps;
    reg clk=0,rst_n=0,scan=0,read_en=0,host_we=0,flip=0,slot=0;
    reg [3:0] addr=0;
    reg [31:0] data=0;
    reg [38:0] mask=0;
    wire busy,enqueue,writeback,pending,wr_en,rd_valid,corr,unc;
    wire [3:0] wr_addr;
    wire [31:0] wr_data,rd_data;
    always #5 clk=~clk;

    controller adapter(
        .clk(clk),.rst_n(rst_n),.scan(scan),.scan_addr(addr),
        .rd_valid(rd_valid),.rd_corrected(corr),.rd_uncorrectable(unc),.rd_data(rd_data),
        .host_we(host_we),.host_addr(addr),.host_data(data),.slot(slot),
        .busy(busy),.enqueue(enqueue),.writeback(writeback),.pending(pending),
        .wr_en(wr_en),.wr_addr(wr_addr),.wr_data(wr_data));
    secded_sram #(.ADDR_W(4),.FAULT_INJECTION(1)) dut(
        .clk(clk),.rst_n(rst_n),.wr_en(wr_en),.wr_addr(wr_addr),.wr_data(wr_data),
        .rd_en(read_en),.rd_addr(addr),.rd_data(rd_data),.rd_valid(rd_valid),
        .rd_corrected(corr),.rd_uncorrectable(unc),
        .inject_en(flip),.inject_addr(addr),.inject_mask(mask));

    integer same=0,other=0,total=0,blocks=0,writes=0,retries=0;
    integer i,j,k,r,h,phase,bit_no;
    reg [31:0] old_word,new_word;
    reg [38:0] delta;
    localparam IDLE=0, PUT=1, FLIP=2, SCAN=3, READ=4;

    task automatic cycle(input integer op,input [3:0] a,input grant,input [31:0] value,
                         input repair,input [1:0] expected_flags);
        reg want_write;
        begin
            @(negedge clk);
            slot=grant; host_we=(op==PUT); read_en=(op==SCAN || op==READ);
            scan=(op==SCAN); flip=(op==FLIP); addr=a; data=value; mask=flip?delta:39'd0;
            @(posedge clk);
            want_write=(op==PUT || repair);
            if ({wr_en,writeback}!=={want_write,repair}) $fatal(1,"Write priority");
            if (op==PUT && {wr_addr,wr_data}!=={a,value}) $fatal(1,"Lost business write");
            if (repair && {wr_addr,wr_data}!=={r[3:0],old_word}) $fatal(1,"Wrong repair");
            if (repair) writes=writes+1;
            #1;
            if (rd_valid!==read_en) $fatal(1,"No read response");
            if (read_en && {rd_data,corr,unc}!=={value,expected_flags})
                $fatal(1,"Read mismatch r=%0d h=%0d phase=%0d",r,h,phase);
        end
    endtask

    initial begin
        #23; rst_n=1;
        // Business write in capture cycle 0, queue hold cycle 1, or commit cycle 2.
        for (phase=0;phase<3;phase=phase+1) begin
            for (k=0;k<3;k=k+1) begin
                bit_no=k==0 ? 0 : (k==1 ? 32 : 38);
                delta=39'd1<<bit_no;
                same=0; other=0;
                for (r=0;r<16;r=r+1) begin
                    for (h=0;h<16;h=h+1) begin
                        old_word=32'ha5a51230+r;
                        new_word=32'h87654320+h;
                        if (busy) $fatal(1,"Queue not drained");
                        cycle(PUT,r,0,old_word,0,0);
                        cycle(FLIP,r,0,0,0,0);
                        cycle(SCAN,r,0,old_word,0,2'b10);
                        for (i=0;i<3;i=i+1) begin
                            cycle(i==phase?PUT:IDLE,h,i==2,new_word,
                                  i==2 && phase<2 && r!=h,0);
                            if (pending!==((i<phase || r!=h) && (i<2 || phase==2)))
                                $fatal(1,"Queue state mismatch");
                        end
                        cycle(IDLE,h,1,0,phase==2 && r!=h,0);
                        if (busy) $fatal(1,"Queue drain");
                        cycle(READ,r,0,r==h?new_word:old_word,0,0);
                        cycle(READ,h,0,new_word,0,0);
                        if (r==h) same=same+1;
                        else begin
                            other=other+1;
                            if (phase==2) retries=retries+1;
                        end
                        total=total+1;
                    end
                end
                $display("BIN phase=%0d bit=%0d cancel=%0d other=%0d",phase,bit_no,same,other);
            end
        end
        // Every two-bit mask, including two parity bits with unchanged payload.
        for (r=0;r<16;r=r+1) begin
            old_word=32'hc5c52460+r;
            for (i=0;i<39;i=i+1) begin
                for (j=i+1;j<39;j=j+1) begin
                    delta=(39'd1<<i)|(39'd1<<j);
                    cycle(PUT,r,0,old_word,0,0);
                    cycle(FLIP,r,0,0,0,0);
                    cycle(SCAN,r,0,old_word^delta[31:0],0,2'b01);
                    cycle(IDLE,r,0,0,0,0);
                    if (busy) $fatal(1,"Illegal double-error enqueue");
                    cycle(IDLE,r,1,0,0,0);
                    cycle(READ,r,0,old_word^delta[31:0],0,2'b01);
                    blocks=blocks+1;
                end
            end
            $display("DOUBLE address=%0d cumulative=%0d",r,blocks);
        end
        if (total!=2304 || blocks!=11856 || retries!=720 || writes!=2160)
            $fatal(1,"Matrix incomplete");
        $display("PASS collisions=%0d writes=%0d retries=%0d double_blocked=%0d",total,writes,retries,blocks);
        $finish;
    end
    initial begin #1100000; $fatal(1,"Matrix timeout"); end
endmodule
