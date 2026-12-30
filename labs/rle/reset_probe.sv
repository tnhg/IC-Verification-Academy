// Interrupt three independent protocol states between edges.
module reset_probe;
    reg clk=0, rst_n=0, s_valid=0, s_last=0, m_ready=0;
    reg [31:0] s_data=0;
    wire s_ready, m_valid, m_last;
    wire [31:0] m_data, input_samples, output_runs;
    wire [7:0] m_count;
    trace_rle32 dut (.*);
    always #5 clk = !clk;

    task automatic beat(input valid, input [31:0] data, input tail, ready,
                        input expect_take, expect_send);
        begin
            @(negedge clk);
            rst_n=1;
            s_valid=valid;
            s_data=data;
            s_last=tail;
            m_ready=ready;
            #1;
            if ((s_valid && s_ready) !== expect_take || (m_valid && m_ready) !== expect_send)
                $fatal(1,"Unexpected transfer");
            @(posedge clk);
            #1;
        end
    endtask

    task automatic interrupt(input [31:0] samples, input occupied, input tail, input [7:0] length);
        begin
            if (input_samples !== samples || output_runs !== 0 || m_valid !== occupied ||
                (occupied && (m_last !== tail || m_count !== length || m_data !== 32'hca11)))
                $fatal(1,"Wrong pre-reset state");
            #1;
            rst_n=0;
            #1;
            // This check occurs two time units before even the next falling edge.
            if (clk !== 1 || input_samples !== 0 || output_runs !== 0 || m_valid !== 0 ||
                m_count !== 0 || m_last !== 0 || m_data !== 0 || s_ready !== 1)
                $fatal(1,"Asynchronous clear failed");
            s_valid=0;
            s_last=0;
            @(posedge clk);
            #1;
        end
    endtask

    initial begin
        // Cancel an unfinished repetition.
        beat(1,'hca11,0,0,1,0);
        beat(1,'hca11,0,0,1,0);
        interrupt(2,0,0,0);
        // A change requests a flush. The new word is still unaccepted.
        beat(1,'hca11,0,0,1,0);
        beat(1,'hbeef,1,0,0,0);
        interrupt(1,1,0,1);
        // Interrupt the final run after an extra held cycle.
        beat(1,'hca11,0,0,1,0);
        beat(1,'hca11,1,0,1,0);
        beat(0,0,0,0,0,0);
        interrupt(2,1,1,2);
        // A new one-word frame must not inherit anything.
        beat(1,'h7777,1,0,1,0);
        if (m_data !== 32'h7777 || m_count !== 1 || m_last !== 1 || m_valid !== 1)
            $fatal(1,"First frame after reset");
        beat(0,0,0,1,0,1);
        if (input_samples !== 1 || output_runs !== 1 || m_valid !== 0)
            $fatal(1,"Counter restart");
        $display("RESET PASS partial=1 change=1 stalled_last=1 new_samples=1 new_runs=1");
        $finish;
    end
    initial #500 $fatal(1,"Watchdog");
endmodule
