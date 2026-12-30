// A synchronous FIFO with a deliberately explicit boundary policy.
// Requests at full/empty are gated by pre-edge occupancy, even on simultaneous requests.
`timescale 1ns/1ps
module fifo(input logic clk, reset, wr, rd, input logic [7:0] din,
            output logic [2:0] used, output logic [7:0] dout);
    logic [7:0] mem [0:3];
    logic [1:0] head, tail;
    wire pop = rd && used != 0;
    wire push = wr && used < 4;
    always_ff @(posedge clk) begin
        if (reset) begin
            head <= 0;
            tail <= 0;
            used <= 0;
            dout <= 0;
        end else begin
            if (push) begin
                mem[tail] <= din;
                tail <= tail + 1'b1;
            end
            if (pop) begin
                dout <= mem[head];
                head <= head + 1'b1;
            end
            case ({push,pop})
                2'b10: used <= used + 1'b1;
                2'b01: used <= used - 1'b1;
                default: used <= used;
            endcase
        end
    end
endmodule

module wave;
    logic clk = 0, reset = 1, wr = 0, rd = 0;
    logic [7:0] din = 0;
    wire [7:0] dout;
    wire [2:0] used;
    fifo dut(.*);
    always #5 clk = !clk;
    integer fd, status;
    initial begin
        fd = $fopen("vectors.txt", "r");
        if (!fd) $fatal(1, "vectors missing");
        for (int i=1; i<=12; i++) begin
            @(negedge clk);
            reset = 0;
            status = $fscanf(fd,"%b %b\n",wr,rd);
            if (status != 2) $fatal(1, "bad vector");
            din = i;
            @(posedge clk);
            #1;
            $display("TRACE %0d %0d %0d",i,used,dout);
        end
        $finish;
    end
endmodule
