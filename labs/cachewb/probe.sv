`timescale 1ns/1ps
`default_nettype none
// The expected bus comes from model.py. No access to private DUT state.
// During demonstration only, allow a wrong write address to reach the
// first ack, so the evidence distinguishes a request from a memory change.
module probe #(parameter WAYS=1, SETS=2, WORDS=4);
    reg clk=0, rst_n, cpu_req, cpu_we, mem_ack;
    always #5 clk=!clk;
    reg [31:0] cpu_addr, cpu_wdata, mem_rdata;
    reg [3:0] cpu_be;
    wire cpu_ready, mem_req, mem_we;
    wire [31:0] cpu_rdata, mem_addr, mem_wdata, stat_hits, stat_misses, stat_writebacks;
    cache_controller #(.NUM_WAYS(WAYS),.NUM_SETS(SETS),.BLOCK_WORDS(WORDS)) dut (.*);

    reg xmem, xwr, xready;
    reg [31:0] xbase, beat, xbus, xvalue, xhits, xmisses, xwb;
    reg [31:0] a, b, hit_value;
    reg [3:0] mask;
    reg [31:0] stored_base, stored_data;
    reg parked, stored_we, pending_write;
    integer src, dst, rc, tick, count, mode, nbeat=0, nwait=0;
    wire [31:0] actual_bus=mem_req ? (mem_we ? mem_wdata : mem_rdata) : 32'd0;
    initial begin
        if (!$value$plusargs("mode=%d",mode) || !$value$plusargs("count=%d",count))
            $fatal(1,"Missing configuration");
        if (count<1 || mode<0 || mode>2) $fatal(1,"Bad configuration");
        src=$fopen("vectors.hex","r");
        dst=$fopen("writes.txt","w");
        if (!src || !dst) $fatal(1,"Cannot open vector I/O");
        a=32'h11223344;
        b=32'h55667788;
        hit_value=0;
        mask=0;
        parked=0;
        rst_n=0;
        for (tick=0;tick<count;tick=tick+1) begin
            @(negedge clk);
            rc=$fscanf(src,"%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                rst_n,cpu_req,cpu_we,cpu_addr,cpu_wdata,cpu_be,xmem,xwr,xbase,beat,mem_ack,xbus,
                xready,xvalue,xhits,xmisses,xwb);
            if (rc!=17 || cpu_addr[1:0]!=0 || beat>=WORDS) $fatal(1,"Invalid vector tick=%0d",tick);
            mem_rdata=(xmem && !xwr) ? xbus : 32'd0;
            if (cpu_req) pending_write=cpu_we;
            if (cpu_req && cpu_we) mask=cpu_be;
            @(posedge clk);
            if (mode==2)
                $display("TRACE tick=%0d rst_n=%b cpu=%b we=%b addr=%02h data=%08h be=%04b mem=%b wr=%b base=%02h beat=%0d ack=%b bus=%08h",
                    tick,rst_n,cpu_req,cpu_we,cpu_addr[7:0],cpu_wdata,cpu_be,mem_req,mem_we,
                    mem_req ? mem_addr[7:0] : 8'd0,beat,mem_ack,actual_bus);
            if ({mem_req,mem_we}!=={xmem,xwr} || actual_bus!==xbus)
                $fatal(1,"Bus control/data tick=%0d expected=%08h actual=%08h",tick,xbus,actual_bus);
            if (mem_req && (mem_addr%(4*WORDS))!==0) $fatal(1,"Misaligned burst");
            if (parked && ({mem_req,mem_we,mem_addr}!=={1'b1,stored_we,stored_base} ||
                            (mem_we && mem_wdata!==stored_data))) $fatal(1,"Unstable wait");
            parked=mem_req && !mem_ack;
            stored_base=mem_addr;
            stored_we=mem_we;
            stored_data=mem_wdata;
            if (mem_req && mem_addr!==xbase && !(mode==2 && mem_we))
                $fatal(1,"Burst address tick=%0d expected=%08h actual=%08h",tick,xbase,mem_addr);
            if (parked) nwait=nwait+1;
            if (mem_ack) begin
                nbeat=nbeat+1;
                if (!mem_req) $fatal(1,"Unexpected ack");
                if (mem_we) begin
                    $fdisplay(dst,"%08h %08h",mem_addr+4*beat,mem_wdata);
                    if (mem_addr+4*beat==32'h10) a=mem_wdata;
                    if (mem_addr+4*beat==32'h30) b=mem_wdata;
                end
            end
            #1;
            if (mode==2)
                $display("AFTER tick=%0d ready=%b value=%08h a=%08h b=%08h hits=%0d misses=%0d wb=%0d",
                    tick,cpu_ready,cpu_ready && !pending_write ? cpu_rdata : 32'd0,a,b,stat_hits,stat_misses,stat_writebacks);
            if (mem_ack && stored_we && stored_base!==xbase)
                $fatal(1,"WRITEBACK_ADDRESS tick=%0d expected=%08h actual=%08h data=%08h",tick,xbase,stored_base,stored_data);
            if ({cpu_ready,stat_hits,stat_misses,stat_writebacks}!=={xready,xhits,xmisses,xwb})
                $fatal(1,"Completion/statistics tick=%0d",tick);
            if (xready && mode!=0 && tick==12) hit_value=cpu_rdata;
            if (xready && !pending_write && cpu_rdata!==xvalue)
                $fatal(1,"CPU data tick=%0d expected=%08h actual=%08h",tick,xvalue,cpu_rdata);
        end
        if (!$feof(src) || parked || mem_req || cpu_ready) $fatal(1,"Incomplete drain");
        $fclose(src);
        $fclose(dst);
        if (mode!=0)
            $display("MASK %04b 11223344 deadbeef %08h %08h %08h",mask,hit_value,a,b);
        $display("PROBE PASS ticks=%0d hits=%0d misses=%0d wb=%0d beats=%0d waits=%0d",
            tick,stat_hits,stat_misses,stat_writebacks,nbeat,nwait);
        $finish;
    end
    initial #1000000 $fatal(1,"Timeout");
endmodule
`default_nettype wire
