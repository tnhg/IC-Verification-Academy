module tb #(parameter integer BUG=0);
    timeunit 1ns;
    timeprecision 1ps;
    localparam [31:0] A=32'ha5a51234, B=32'h87654321, C=32'h11223344;
    reg clk=0, rst_n=0, scan=0, read_en=0, host_we=0, flip=0, slot=0;
    reg [3:0] addr=0;
    reg [31:0] arg=0;
    wire busy,enqueue,writeback,pending,wr_en,rd_valid,corr,unc;
    wire [3:0] wr_addr;
    wire [31:0] wr_data,rd_data;
    always #5 clk=~clk;

    controller #(.BUG(BUG)) adapter(
        .clk(clk),.rst_n(rst_n),.scan(scan),.scan_addr(addr),
        .rd_valid(rd_valid),.rd_corrected(corr),.rd_uncorrectable(unc),.rd_data(rd_data),
        .host_we(host_we),.host_addr(addr),.host_data(arg),.slot(slot),
        .busy(busy),.enqueue(enqueue),.writeback(writeback),.pending(pending),
        .wr_en(wr_en),.wr_addr(wr_addr),.wr_data(wr_data));
    secded_sram #(.ADDR_W(4),.FAULT_INJECTION(1)) dut(
        .clk(clk),.rst_n(rst_n),.wr_en(wr_en),.wr_addr(wr_addr),.wr_data(wr_data),
        .rd_en(read_en),.rd_addr(addr),.rd_data(rd_data),.rd_valid(rd_valid),
        .rd_corrected(corr),.rd_uncorrectable(unc),
        .inject_en(flip),.inject_addr(addr),.inject_mask({7'b0,arg}));

    // The reference uses intended writes and known flips. It never reads DUT internals.
    reg [31:0] original[0:15],damage[0:15];
    reg [31:0] wanted;
    reg wc,wu;
    integer tick=0,illegal=-1,repairs=0,reads=0;
    task automatic step(input string op,input [3:0] a,input [31:0] d,
                        input grant,input expect_repair);
        reg accepted,queued,before_pending,back,bad;
        reg [3:0] wa;
        reg [31:0] wd,expected_write;
        integer n;
        begin
            @(negedge clk);
            rst_n=(op!="reset"); host_we=(op=="host");
            scan=(op=="scan"); read_en=(op=="read" || op=="scan");
            flip=(op=="flip"); slot=grant; addr=a; arg=d;
            @(posedge clk);
            if (scan && busy) $fatal(1,"Overlapping scans");
            if (read_en && wr_en || flip && (wr_en || read_en || busy))
                $fatal(1,"Unsound stimulus");
            // Freeze the actual write transaction before the nonblocking updates.
            accepted=wr_en; wa=wr_addr; wd=wr_data;
            before_pending=pending; back=writeback; queued=enqueue;
            if (!rst_n) begin wanted=0; wc=0; wu=0; end
            if (host_we) begin original[a]=d; damage[a]=0; end
            if (flip) damage[a]=damage[a]^d;
            if (expect_repair) begin
                if (host_we || !grant || $countones(damage[3])!=1) $fatal(1,"Bad repair plan");
                damage[3]=0;
                repairs=repairs+1;
            end
            expected_write=host_we ? d : (expect_repair ? original[3] : 32'd0);
            bad=({accepted,back}!=={(host_we||expect_repair),expect_repair}) ||
                (accepted && (wa!==(host_we?a:4'd3) || wd!==expected_write));
            if (read_en) begin
                n=$countones(damage[a]);
                if (n>2 || (^original[a])===1'bx) $fatal(1,"Outside model");
                wanted=original[a] ^ ((n==2)?damage[a]:32'd0);
                wc=(n==1); wu=(n==2);
                reads=reads+1;
            end
            #1;
            // raw is a teaching observation of address 3, checked separately in Python.
            $display("TRACE tick=%0d ns=%0d op=%s addr=%0d arg=%08x slot=%b pre=%b add=%b pending=%b wb=%b write=%b wa=%0d wd=%08x raw=%010x valid=%b data=%08x corr=%b unc=%b want=%08x wc=%b wu=%b",
                tick,$time,op,a,d,grant,before_pending,queued,pending,back,accepted,wa,wd,
                dut.memory[3],rd_valid,rd_data,corr,unc,wanted,wc,wu);
            if (illegal>=0) begin
                if (tick!=illegal+1 || !read_en || rd_valid!==1 || addr!=3 || bad)
                    $fatal(1,"Missing diagnostic read");
                $fatal(1,"READBACK tick=%0d illegal=%0d data=%08x unc=%b want=%08x wu=%b",
                       tick,illegal,rd_data,unc,wanted,wu);
            end
            if ({rd_valid,rd_data,corr,unc}!=={read_en,wanted,wc,wu})
                $fatal(1,"Unexpected read pins tick=%0d",tick);
            if (bad) begin
                illegal=tick;
                $display("ILLEGAL tick=%0d wb=%b write=%b wd=%08x expected_write=%b expected_wd=%08x",
                         tick,back,accepted,wd,(host_we||expect_repair),expected_write);
            end
            tick=tick+1;
        end
    endtask

    initial begin
        // No automatic repair. Two independently introduced flips can accumulate.
        step("reset",3,0,0,0);
        step("host",3,A,0,0);
        step("flip",3,1,0,0);
        step("read",3,0,0,0);
        step("read",3,0,0,0);
        step("flip",3,2,0,0);
        step("scan",3,0,0,0);
        step("wait",3,0,0,0);
        step("slot",3,0,1,0);
        step("read",3,0,0,0);
        // An actual repair separates the two flips.
        step("host",3,A,0,0);
        step("flip",3,1,0,0);
        step("scan",3,0,0,0);
        step("wait",3,0,0,0);
        step("slot",3,0,1,1);
        step("flip",3,2,0,0);
        step("read",3,0,0,0);
        // An unrelated write wins the port, then maintenance can retry.
        step("scan",3,0,0,0);
        step("wait",3,0,0,0);
        step("host",9,C,1,0);
        step("slot",3,0,1,1);
        step("read",3,0,0,0);
        step("read",9,0,0,0);
        // A newer value arrives while the repair is queued.
        step("host",3,A,0,0);
        step("flip",3,1,0,0);
        step("scan",3,0,0,0);
        step("wait",3,0,0,0);
        step("host",3,B,0,0);
        step("slot",3,0,1,0);
        step("read",3,0,0,0);
        // A business write targets the same address on the commit edge.
        step("host",3,A,0,0);
        step("flip",3,1,0,0);
        step("scan",3,0,0,0);
        step("wait",3,0,0,0);
        step("host",3,B,1,0);
        step("read",3,0,0,0);
        // A matching host write arrives on the response capture edge.
        step("host",3,A,0,0);
        step("flip",3,1,0,0);
        step("scan",3,0,0,0);
        step("host",3,B,0,0);
        step("slot",3,0,1,0);
        step("read",3,0,0,0);
        if (illegal>=0 || tick!=42 || reads!=15 || repairs!=2 || busy) $fatal(1,"Incomplete run");
        $display("PASS steps=%0d reads=%0d repairs=%0d",tick,reads,repairs);
        $finish;
    end
    initial begin #1000; $fatal(1,"Watchdog timeout"); end
endmodule
