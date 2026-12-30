// Drive a complete vector on the falling side. Compare at the rising edge,
// before the DUT's nonblocking assignments can update outputs.
`timescale 1ns/1ps
module probe;
    logic pclk=0, presetn, psel, penable, pwrite, hw_evt;
    logic [11:0] paddr;
    logic [31:0] pwdata;
    logic [3:0] pstrb;
    wire [31:0] prdata;
    wire pready, pslverr, irq_o;
    apb_regbank dut(.*);
    apb_protocol_checker checker_bus(.*);

    logic ready_expected, error_expected, irq_expected;
    logic [31:0] read_expected;
    integer fd, tick, lines, transfers=0, waits=0, errors=0;
    bit trace_on;
    initial begin
        trace_on = $test$plusargs("trace");
        if (!$value$plusargs("lines=%d",lines) || lines <= 0) $fatal(1,"missing length");
        fd = $fopen("vectors.txt","r");
        if (fd == 0) $fatal(1,"no vectors");
        for (tick=0;tick<lines;tick++) begin
            if ($fscanf(fd,"%b %b %b %b %h %h %h %b %b %b %h %b\n",
                        presetn,psel,penable,pwrite,paddr,pwdata,pstrb,hw_evt,
                        ready_expected,error_expected,read_expected,irq_expected) != 12)
                $fatal(1,"short input at %0d",tick);
            #5;
            pclk = 1;
            if (psel && penable && pready) transfers++;
            if (psel && penable && !pready) waits++;
            if (pslverr) errors++;
            if (trace_on)
                $display("TRACE tick=%0d rstn=%b sel=%b en=%b wr=%b addr=%03h data=%08h strb=%04b evt=%b ready=%b err=%b rd=%08h irq=%b expect=%08h count=%0d",
                         tick,presetn,psel,penable,pwrite,paddr,pwdata,pstrb,hw_evt,
                         pready,pslverr,prdata,irq_o,read_expected,transfers);
            if ({pready,pslverr,irq_o} !== {ready_expected,error_expected,irq_expected})
                $fatal(1,"CONTROL tick=%0d addr=%03h",tick,paddr);
            if (prdata !== read_expected)
                $fatal(1,"READ_MISMATCH tick=%0d addr=%03h expected=%08h actual=%08h",tick,paddr,read_expected,prdata);
            #1;
            // Only print the registered bus response on the first wait cycle.
            if (trace_on && !ready_expected)
                $display("AFTER tick=%0d ready=%b rd=%08h",tick,pready,prdata);
            #4;
            pclk = 0;
        end
        if ($fgetc(fd) != -1) $fatal(1,"extra input");
        $fclose(fd);
        $display("PROBE PASS cycles=%0d transfers=%0d waits=%0d errors=%0d",lines,transfers,waits,errors);
        $finish;
    end
endmodule
