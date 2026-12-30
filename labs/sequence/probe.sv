`timescale 1ns/1ps
// Compare at the correct side of the sampling edge, using only DUT ports.
module probe #(parameter MOORE = 1, OVERLAP = 1);
    logic i_clk = 0, i_rstn = 1, i_data = 0;
    wire o_detect;
    seq_detect dut (.*);
    integer run_length = 0;
    logic previous = 0;

    // No clock edge inside this pulse. Check that partial history is discarded.
    task automatic clear;
        begin
            i_rstn = 0;
            #1;
            if (o_detect !== 0) $fatal(1, "RESET_FAIL output=%b", o_detect);
            i_rstn = 1;
            #1;
            if (o_detect !== 0) $fatal(1, "RESET_RELEASE output=%b", o_detect);
            run_length = 0;
            previous = 0;
        end
    endtask

    // Drive with the clock low. Count consecutive ones, not state numbers.
    task automatic feed(input bit value, input integer position, input bit trace);
        logic want, edge_before, aligned;
        begin
            i_data = value;
            #2;
            run_length = value ? run_length + 1 : 0;
            want = run_length >= 4 && (OVERLAP || run_length % 4 == 0);
            edge_before = o_detect;
            if (MOORE && edge_before !== previous)
                $fatal(1, "PRE_EDGE position=%0d expected=%b got=%b", position, previous, edge_before);
            i_clk = 1;
            #2;
            aligned = MOORE ? o_detect : edge_before;
            if (trace)
                $display("BIT position=%0d in=%b before=%b expected=%b got=%b",
                         position, value, edge_before, want, aligned);
            if (aligned !== want)
                $fatal(1, "DETECT_MISMATCH position=%0d run=%0d expected=%b got=%b",
                       position, run_length, want, aligned);
            previous = want;
            i_clk = 0;
            #1;
        end
    endtask

    integer pos, word, checked = 0, hits = 0;
    initial begin
        $display("MODE moore=%0d overlap=%0d", MOORE, OVERLAP);
        clear();
        for (pos = 1; pos <= 9; pos = pos + 1) feed(pos <= 8, pos, 1);

        // Assert asynchronous reset while output is high. For Mealy, three
        // accepted ones plus a held high input already assert the output.
        clear();
        repeat (MOORE ? 4 : 3) feed(1, 0, 0);
        if (o_detect !== 1) $fatal(1, "RESET_SETUP");
        clear();
        repeat (4) feed(1, 0, 0);
        clear();
        repeat (3) feed(1, 0, 0);
        clear();
        feed(1, 0, 0);
        $display("RESET PASS output_was_high=1 interrupted_run=3");

        for (word = 0; word < 1024; word = word + 1) begin
            clear();
            for (pos = 1; pos <= 10; pos = pos + 1) begin
                feed(word[10-pos], pos, 0);
                checked = checked + 1;
                if (previous) hits = hits + 1;
            end
        end
        $display("SWEEP PASS words=%0d bits=%0d hits=%0d", word, checked, hits);
        $finish;
    end
endmodule
