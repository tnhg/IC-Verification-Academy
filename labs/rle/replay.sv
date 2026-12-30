// Drive every sample until acceptance, recording only completed output transfers.
module replay;
    reg clk=0, rst_n=0, s_valid=0, s_last=0, m_ready=0;
    reg [31:0] s_data=0;
    wire s_ready, m_valid, m_last;
    wire [31:0] m_data, input_samples, output_runs;
    wire [7:0] m_count;
    trace_rle32 dut (.*);
    always #5 clk = !clk;

    integer src, dst, samples, runs, gap;
    integer tick=0, accepted=0, sent=0, delivered=0, s_frames=0, m_frames=0;
    integer blocked=0, held=0, terminal_held=0;
    reg [31:0] next_word;
    reg next_last, pending=0, paused=0, done=0;
    reg [40:0] previous;

    initial begin
        if (!$value$plusargs("SAMPLES=%d",samples) || !$value$plusargs("RUNS=%d",runs))
            $fatal(1,"Missing case size");
        src = $fopen("samples.txt","r");
        dst = $fopen("actual.txt","w");
        if (!src || !dst) $fatal(1,"Missing files");
        repeat (2) @(posedge clk);
        while (!done) begin
            @(negedge clk);
            rst_n = 1;
            if (!pending && accepted < samples) begin
                if ($fscanf(src,"%h %d %d\n",next_word,next_last,gap) != 3)
                    $fatal(1,"Short sample file");
                pending = 1;
            end
            s_valid = pending && gap == 0;
            if (pending && gap > 0) gap = gap-1;
            s_data = s_valid ? next_word : 0;
            s_last = s_valid && next_last;
            m_ready = (tick % 23 >= 5) && (tick % 101 < 90);
            #1;
            if ((^{s_ready,m_valid,m_data,m_count,m_last,input_samples,output_runs}) === 1'bx)
                $fatal(1,"Unknown bus tick=%0d",tick);
            if (input_samples !== accepted || output_runs !== sent)
                $fatal(1,"Counter mismatch tick=%0d",tick);
            if (paused && (!m_valid || {m_data,m_count,m_last} !== previous))
                $fatal(1,"Changed during stall tick=%0d",tick);
            if (m_valid && (m_count==0 || m_count + delivered > accepted || sent >= runs ||
                            (m_last && m_frames >= s_frames)))
                $fatal(1,"Premature output tick=%0d",tick);
            if (s_valid && !s_ready) blocked = blocked+1;
            paused = m_valid && !m_ready;
            previous = {m_data,m_count,m_last};
            if (paused) begin
                held = held+1;
                if (m_last) terminal_held = terminal_held+1;
            end
            done = (accepted == samples && sent == runs && !m_valid && !pending);
            @(posedge clk);
            if (s_valid && s_ready) begin
                pending = 0;
                accepted = accepted+1;
                if (s_last) s_frames = s_frames+1;
            end
            if (m_valid && m_ready) begin
                $fdisplay(dst,"%08x %0d %b",m_data,m_count,m_last);
                delivered = delivered+m_count;
                sent = sent+1;
                if (m_last) m_frames = m_frames+1;
            end
            tick = tick+1;
            if (tick > 500000) $fatal(1,"No progress");
        end
        #1;
        $fclose(src);
        $fclose(dst);
        if (delivered != samples || m_frames != s_frames || held==0 || terminal_held==0 ||
            blocked==0 || m_valid || output_runs !== runs || input_samples !== samples)
            $fatal(1,"Conservation or coverage failure");
        $display("REPLAY PASS ticks=%0d samples=%0d runs=%0d frames=%0d blocked=%0d held=%0d terminal_held=%0d",
                 tick,samples,runs,m_frames,blocked,held,terminal_held);
        $finish;
    end
endmodule
