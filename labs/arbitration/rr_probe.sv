`timescale 1ns/1ps
// Three requesters. Only observe grant, never read the RTL pointer.
module rr_probe;
    reg clk = 0, rst_n = 1, accept = 0;
    reg [2:0] request = 0;
    wire [2:0] grant;
    always #5 clk = ~clk;
    round_robin_arbiter #(.WIDTH(3)) dut (.*);

    // Read each row left-to-right, choosing the first requesting lane.
    // Encode the 3 priority orders explicitly, independently of RTL indexing.
    function automatic [2:0] offer(input integer start, input [2:0] mask);
        case (start)
            0: offer = mask[0] ? 1 : mask[1] ? 2 : mask[2] ? 4 : 0;
            1: offer = mask[1] ? 2 : mask[2] ? 4 : mask[0] ? 1 : 0;
            2: offer = mask[2] ? 4 : mask[0] ? 1 : mask[1] ? 2 : 0;
            default: offer = 3'bxxx;
        endcase
    endfunction

    function automatic integer successor(input integer start, input [2:0] winner);
        case (winner)
            3'b001: successor = 1;
            3'b010: successor = 2;
            3'b100: successor = 0;
            default: successor = start;
        endcase
    endfunction

    integer transactions, cycles;
    // Calls start and end at a falling edge. Compare pre-handshake offers.
    task automatic step(input [2:0] req, input bit take, input [2:0] expected,
                        input integer trace_id);
        begin
            request = req;
            accept = take;
            #1;
            if (trace_id >= 0)
                $display("STEP %0d req=%b accept=%b expected=%b got=%b",
                         trace_id, request, accept, expected, grant);
            if (grant !== expected)
                $fatal(1, "GRANT_MISMATCH step=%0d req=%b accept=%b expected=%b got=%b",
                       trace_id, request, accept, expected, grant);
            @(posedge clk);
            cycles = cycles + 1;
            if (accept && (|grant)) transactions = transactions + 1;
            @(negedge clk);
        end
    endtask

    task automatic reset_priority;
        begin
            request = 3'b111;
            accept = 0;
            rst_n = 0;
            #1;
            rst_n = 1;
            #1;
            // The reset pulse ended before a rising edge.
            if (grant !== 3'b001) $fatal(1, "ASYNC_RESET grant=%b", grant);
            @(negedge clk);
        end
    endtask

    integer start, mask, take, following, checks = 0;
    reg [2:0] expected;

    initial begin
        @(negedge clk);
        reset_priority();
        // If lane 1 won, lane 2 is next. Hold accept low, then change
        // request while stalled. The offer may change, priority may not.
        step(3'b010, 1, 3'b010, 0);
        step(3'b111, 0, 3'b100, 1);
        step(3'b011, 0, 3'b001, 2);
        step(3'b111, 1, 3'b100, 3);
        step(3'b111, 0, 3'b001, 4);
        $display("CHECK sparse PASS steps=5");

        for (start = 0; start < 3; start = start + 1)
            for (mask = 0; mask < 8; mask = mask + 1)
                for (take = 0; take < 2; take = take + 1) begin
                    reset_priority();
                    // Force a known start without relying on sparse requests.
                    if (start > 0) step(7, 1, 1, -1);
                    if (start > 1) step(7, 1, 2, -1);
                    expected = offer(start, mask);
                    step(mask, take, expected, -1);
                    following = take ? successor(start, expected) : start;
                    // All requests asserted makes the hidden priority observable.
                    step(7, 0, 1 << following, -1);
                    checks = checks + 1;
                end
        $display("CHECK transitions PASS cases=%0d", checks);

        // Lane 2 stays asserted. Seven stalled cycles must NOT consume
        // its allowance of three accepted transfers.
        reset_priority();
        transactions = 0;
        cycles = 0;
        repeat (2) step(7,0,1,-1);
        step(7,1,1,5);
        repeat (3) step(6,0,2,-1);
        step(6,1,2,6);
        repeat (2) step(5,0,4,-1);
        step(5,1,4,7);
        if (cycles != 10 || transactions != 3) $fatal(1, "BAD_COUNT");
        $display("CHECK progress PASS cycles=%0d accepted=%0d target=2", cycles, transactions);
        $finish;
    end

    initial #10000 $fatal(1, "TIMEOUT");
endmodule
