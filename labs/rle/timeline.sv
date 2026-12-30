// One frame with 256 equal samples followed by a one-sample frame of the same value.
// Log raw interface wires before the rising edge. Only valid payloads have meaning.
module timeline;
    reg clk=0, rst_n=0, s_valid=0, s_last=0, m_ready=0;
    reg [31:0] s_data=0;
    wire s_ready, m_valid, m_last;
    wire [31:0] m_data, input_samples, output_runs;
    wire [7:0] m_count;
    trace_rle32 dut (.*);
    always #5 clk = !clk;

    localparam [31:0] WORD = 32'ha5a55a5a;
    integer tick, accepted=0, sent=0, decoded=0, frames=0;
    reg pending=0, paused=0;
    reg [32:0] last_in;
    reg [40:0] last_out;
    reg expected_last;
    initial begin
        for (tick=0; tick<265; tick=tick+1) begin
            @(negedge clk);
            rst_n = (tick != 0);
            s_valid = rst_n && accepted < 257;
            s_data = s_valid ? WORD : 0;
            s_last = s_valid && accepted >= 255;
            m_ready = !(tick == 257 || tick == 258);
            #1;
            $display("TRACE tick=%0d rst_n=%b sv=%b sr=%b sd=%08x sl=%b mv=%b mr=%b md=%08x mc=%0d ml=%b take=%b send=%b samples=%0d runs=%0d",
              tick,rst_n,s_valid,s_ready,s_data,s_last,m_valid,m_ready,m_data,m_count,m_last,
              s_valid && s_ready,m_valid && m_ready,input_samples,output_runs);
            if ((^{s_ready,m_valid,m_data,m_count,m_last,input_samples,output_runs}) === 1'bx)
                $fatal(1,"Unknown interface at tick=%0d",tick);
            if (input_samples !== accepted || output_runs !== sent)
                $fatal(1,"Counter mismatch tick=%0d",tick);
            if (pending && (!s_valid || {s_data,s_last} !== last_in))
                $fatal(1,"Input changed during stall tick=%0d",tick);
            if (paused && (!m_valid || {m_data,m_count,m_last} !== last_out))
                $fatal(1,"Output changed during stall tick=%0d",tick);
            if (m_valid) begin
                if (sent >= 3 || m_data !== WORD || m_count !== (sent==0 ? 8'd255 : 8'd1))
                    $fatal(1,"Wrong run tick=%0d",tick);
                expected_last = sent != 0;
                if (m_last !== expected_last)
                    $fatal(1,"EARLY_LAST tick=%0d accepted=%0d run=%0d expected=%b got=%b",
                           tick,accepted,sent,expected_last,m_last);
                if (decoded + m_count > accepted)
                    $fatal(1,"Unaccepted sample escaped tick=%0d",tick);
            end
            pending = s_valid && !s_ready;
            paused = m_valid && !m_ready;
            last_in = {s_data,s_last};
            last_out = {m_data,m_count,m_last};
            @(posedge clk);
            if (s_valid && s_ready) accepted = accepted+1;
            if (m_valid && m_ready) begin
                decoded = decoded+m_count;
                sent = sent+1;
                if (m_last) frames = frames+1;
            end
            #1;
        end
        if (accepted != 257 || sent != 3 || decoded != accepted || frames != 2 || m_valid || pending)
            $fatal(1,"Failed to drain");
        $display("TIMELINE PASS ticks=265 samples=257 runs=3 frames=2");
        $finish;
    end
    initial #4000 $fatal(1,"Watchdog");
endmodule
