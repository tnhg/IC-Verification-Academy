module sweep;
    timeunit 1ns;
    timeprecision 1ps;
    reg clk=0,rst_n=0,we=0,re=0,inj=0;
    reg [31:0] d=0;
    reg [3:0] addr=0;
    reg [38:0] mask=0;
    wire [31:0] q[0:1];
    wire valid[0:1],corr[0:1],unc[0:1];
    always #5 clk=~clk;

    // Identical stimulus on two instances. Only example 1 has an enabled injection port.
    for (genvar k=0;k<2;k=k+1) begin : bank
        secded_sram #(.ADDR_W(4),.FAULT_INJECTION(k)) dut(
            .clk(clk),.rst_n(rst_n),.wr_en(we),.wr_addr(addr),.wr_data(d),
            .rd_en(re),.rd_addr(addr),.rd_data(q[k]),.rd_valid(valid[k]),
            .rd_corrected(corr[k]),.rd_uncorrectable(unc[k]),
            .inject_en(inj),.inject_addr(addr),.inject_mask(mask));
    end

    // A distinct word per address, including both rails and alternating data.
    function automatic [31:0] word(input [3:0] a);
        case(a)
            0: word=0;
            1: word=32'hffffffff;
            2: word=32'h55555555;
            3: word=32'ha5a51234;
            4: word=32'haaaaaaaa;
            default: word=32'h13579bdf ^ (32'h04020181*a);
        endcase
    endfunction

    integer fd,n=0;
    task automatic drive(input [3:0] a,input [2:0] ctrl,input [38:0] delta);
        begin
            @(negedge clk);
            addr=a; d=word(a); mask=delta; {we,inj,re}=ctrl;
            @(posedge clk); #1;
            if ({valid[1],valid[0]}!=={re,re}) $fatal(1,"VALID addr=%h",a);
        end
    endtask

    task automatic run_case(input [3:0] a,input [38:0] delta,input integer flips);
        reg [31:0] wanted;
        begin
            drive(a,3'b100,0);
            drive(a,3'b010,delta);
            drive(a,3'b001,0);
            wanted=word(a) ^ ((flips==2) ? delta[31:0] : 32'd0);
            if ({q[1],corr[1],unc[1]}!=={wanted,(flips==1),(flips==2)})
                $fatal(1,"INJECTION addr=%h mask=%010x",a,delta);
            if ({q[0],corr[0],unc[0]}!=={word(a),2'b00})
                $fatal(1,"DISABLED addr=%h mask=%010x",a,delta);
            // The raw word is a separate physical tap, validated offline.
            $fdisplay(fd,"%x %010x %010x %08x %b %b %b",a,delta,
                bank[1].dut.memory[a],q[1],valid[1],corr[1],unc[1]);
            n=n+1;
        end
    endtask

    integer i,j,a;
    initial begin
        fd=$fopen("sweep.log","w");
        if (!fd) $fatal(1,"Unable to save measurements");
        $fdisplay(fd,"addr mask raw data valid corr unc");
        #23; rst_n=1;
        for (a=0;a<16;a=a+1) begin
            run_case(a,0,0);
            for (i=0;i<39;i=i+1)
                run_case(a,(39'd1<<i),1);
            for (i=0;i<39;i=i+1)
                for (j=i+1;j<39;j=j+1)
                    run_case(a,(39'd1<<i)|(39'd1<<j),2);
        end
        $fclose(fd);
        if (n!=12496) $fatal(1,"Missing rows");
        // Write all sixteen locations before fetching them in a different order.
        for (a=0;a<16;a=a+1) drive(a,3'b100,0);
        for (a=15;a>=0;a=a-1) begin
            drive(a,3'b001,0);
            if ({q[0],q[1],corr[0],corr[1],unc[0],unc[1]}!=={word(a),word(a),4'd0})
                $fatal(1,"Address alias addr=%h",a);
        end
        $display("SWEEP PASS rows=%0d disabled=%0d addresses=16 reverse_reads=16",n,n);
        $finish;
    end
    initial begin #500000; $fatal(1,"Sweep timeout"); end
endmodule
