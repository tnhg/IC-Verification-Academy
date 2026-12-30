`timescale 1ns/1ps
// Independent pin-level checker. Expected bytes come only from accepted
// input transfers. Each queue entry stores one byte and its packet-end bit.
module probes #(parameter I=4, O=3);
    reg clk=0, rst=1;
    always #5 clk = ~clk;
    reg [I*8-1:0] sd;
    reg [I-1:0] sk;
    reg sv, sl, mr;
    wire [O*8-1:0] md;
    wire [O-1:0] mk;
    wire mv, ml, sr;
    axis_width_converter #(.S_BYTES(I),.M_BYTES(O),.BYTE_W(8)) dut (
        .clk(clk), .rst(rst),
        .s_tvalid(sv), .s_tready(sr), .s_tdata(sd), .s_tkeep(sk), .s_tlast(sl),
        .m_tvalid(mv), .m_tready(mr), .m_tdata(md), .m_tkeep(mk), .m_tlast(ml)
    );

    reg [7:0] pending[0:4095];
    reg endmark[0:4095];
    integer head=0, tail=0, inputs=0, outputs=0, packets=0, tick=0;
    integer source_waits=0, sink_waits=0;
    reg [9*O:0] held_output;
    reg [9*I:0] held_input;
    reg check_out=0, check_in=0, verbose=0;

    task automatic reset;
        @(negedge clk);
        rst=1; sv=0; sd=0; sk=0; sl=0; mr=0;
        repeat (2) @(posedge clk);
        #1;
        if (mv !== 0 || sr !== 0) $fatal(1,"RESET_STATE");
        head=0; tail=0; inputs=0; outputs=0; packets=0;
        source_waits=0; sink_waits=0; check_out=0; check_in=0; tick=0;
        rst=0;
        @(posedge clk); // this implementation registers s_tready
    endtask

    task automatic check_transfer;
        integer j, n;
        reg [O-1:0] keep;
        reg last;
        // Gather at most O bytes and stop as soon as one packet ends.
        n=0; keep=0; last=0;
        for (j=0; j<O; j=j+1) begin
            if (!last && head+j<tail) begin
                keep[j]=1; n=n+1; last=endmark[head+j];
            end
        end
        if (n==0 || (n<O && !last)) $fatal(1,"EARLY_OR_DUPLICATE tick=%0d",tick);
        if (mk !== keep)
            $fatal(1,"KEEP_MISMATCH tick=%0d packet=%0d expected_keep=%b got_keep=%b data=%h",
                   tick,packets+1,keep,mk,md);
        if (ml !== last) $fatal(1,"LAST_MISMATCH tick=%0d",tick);
        for (j=0; j<n; j=j+1)
            if (md[8*j+:8] !== pending[head+j])
                $fatal(1,"BYTE_MISMATCH tick=%0d lane=%0d",tick,j);
        head=head+n;
        outputs=outputs+1;
        if (last) packets=packets+1;
    endtask

    task automatic beat(input reg valid, input [I*8-1:0] data, input [I-1:0] keep,
                        input reg last, input reg ready);
        integer j;
        begin
            @(negedge clk);
            sv=valid; sd=data; sk=keep; sl=last; mr=ready;
            @(posedge clk); // sample the signals on this edge, before NBA updates
            if ((^{sr,mv})===1'bx) $fatal(1,"UNKNOWN_HANDSHAKE");
            if (verbose)
                $display("TRACE tick=%0d sv=%b sr=%b sd=%08h sk=%b sl=%b mv=%b mr=%b md=%06h mk=%b ml=%b",
                         tick,sv,sr,sd,sk,sl,mv,mr,mv?md:{8*O{1'b0}},mv?mk:{O{1'b0}},mv?ml:1'b0);
            if (check_out && (mv!==1 || {md,mk,ml}!==held_output)) $fatal(1,"OUTPUT_CHANGED_WHILE_STALLED");
            if (check_in && (sv!==1 || {sd,sk,sl}!==held_input)) $fatal(1,"INPUT_CHANGED_WHILE_STALLED");
            check_in=sv && !sr; held_input={sd,sk,sl};
            check_out=mv && !mr; held_output={md,mk,ml};
            if (check_in) source_waits=source_waits+1;
            if (check_out) sink_waits=sink_waits+1;
            if (mv && mr) check_transfer();
            if (sv && sr) begin
                if (!sk[0] || (sk & (sk+1))!=0) $fatal(1,"INVALID_STIMULUS");
                for (j=0; j<I; j=j+1)
                    if (sk[j]) begin
                        if (tail>=4096) $fatal(1,"QUEUE_OVERFLOW");
                        pending[tail]=sd[8*j+:8];
                        endmark[tail]=0;
                        tail=tail+1;
                    end
                endmark[tail-1]=sl;
                inputs=inputs+1;
            end
            tick=tick+1;
        end
    endtask

    task automatic drain;
        repeat (12) beat(0,0,0,0,1);
        if (head!=tail || mv!==0 || check_in || check_out) $fatal(1,"DRAIN_INCOMPLETE");
    endtask

    task automatic two_packets;
        verbose=1;
        // Packet A: 11 22 33 44 55. Packet B: a1 a2 a3. Low lanes first.
        beat(1,32'h44332211,4'b1111,0,1);
        beat(1,32'hdeadbe55,4'b0001,1,1);
        beat(1,32'h00a3a2a1,4'b0111,1,0);
        beat(0,0,0,0,0);
        beat(0,0,0,0,1); // first 3 bytes leave
        beat(0,0,0,0,0);
        beat(0,0,0,0,0);
        beat(0,0,0,0,1); // tail of A: only 44 and 55 count
        beat(0,0,0,0,1); // all of B, including a1
        beat(0,0,0,0,1);
        verbose=0;
        drain();
        if (inputs!=3 || outputs!=3 || head!=8 || packets!=2 || sink_waits!=4)
            $fatal(1,"TRACE_COUNTS");
        $display("PACKETS PASS bytes=8 packets=2 transfers=3 stalled_cycles=4");
    endtask

    // Deliberately split some packets into partial interior transfers.
    // The pseudo-random-looking byte pattern is deterministic and every
    // disabled input lane is filled with ones rather than zero padding.
    task automatic sweep;
        integer p, pos, n, j, want;
        reg [8*I-1:0] d;
        reg [I-1:0] k;
        want=0;
        for (p=1; p<=63; p=p+1) begin
            want=want+(p+O-1)/O;
            pos=0;
            while (pos<p) begin
                if ((inputs%11)==3) beat(0,0,0,0,(tick%9)>3);
                n=1+(inputs%I);
                if (n>p-pos) n=p-pos;
                d={8*I{1'b1}};
                k=0;
                for (j=0; j<n; j=j+1) begin
                    d[8*j+:8]=(p*117+(pos+j)*31+9) & 255;
                    k[j]=1;
                end
                beat(1,d,k,pos+n==p,(tick%9)>3);
                while (check_in) beat(1,d,k,pos+n==p,(tick%9)>3);
                pos=pos+n;
            end
        end
        drain();
        if (head!=2016 || packets!=63 || outputs!=want || source_waits==0 || sink_waits==0)
            $fatal(1,"SWEEP_COUNTS");
        $display("SWEEP PASS input_bytes=%0d output_bytes=%0d packets=63 bytes=2016 in=%0d out=%0d source_waits=%0d sink_waits=%0d",
                 I,O,inputs,outputs,source_waits,sink_waits);
    endtask

    task automatic interrupt;
        beat(1,32'h11223344,15,1,0);
        beat(1,32'h99abcdef,3,0,0);
        beat(0,0,0,0,0);
        if (inputs!=2 || !check_out || tail!=6 || head!=0) $fatal(1,"RESET_PRECONDITION");
        reset();
        repeat (4) begin
            beat(0,0,0,0,1);
            if (mv!==0) $fatal(1,"STALE_TRANSFER");
        end
        beat(1,32'hff00fa52,3,1,1);
        drain();
        if (head!=2 || outputs!=1 || inputs!=1 || packets!=1) $fatal(1,"RESTART_COUNTS");
        $display("RESET PASS discarded=6 stale_transfers=0 restart_bytes=52fa");
    endtask

    initial begin
        reset();
        if ($test$plusargs("packets")) two_packets();
        else if ($test$plusargs("sweep")) sweep();
        else if ($test$plusargs("reset")) interrupt();
        else $fatal(1,"NO_CASE");
        $finish;
    end
    initial #100000 $fatal(1,"TIMEOUT");
endmodule
