// ============================================================================
//  main_memory.sv
//
//  Behavioural block-burst main memory model for the cache testbench.
//  NOT synthesizable -- verification only.
//
//  Implements the memory-side protocol described in cache_controller.v:
//    - samples mem_req / mem_we / mem_addr while idle
//    - waits READ_LATENCY (or WRITE_LATENCY) cycles
//    - then issues exactly BLOCK_WORDS mem_ack pulses, word 0 first
//    - optional random bubbles between words (RANDOM_GAPS) to stress the DUT
//
//  Backdoor access for the scoreboard: hierarchical reads/writes of `mem`,
//  or the bd_read / bd_write helpers.
// ============================================================================

`timescale 1ns / 1ps

module main_memory #(
    parameter ADDR_WIDTH    = 32,
    parameter DATA_WIDTH    = 32,
    parameter BLOCK_WORDS   = 4,
    parameter MEM_WORDS     = 8192,   // 32 KB of word-addressed storage
    parameter READ_LATENCY  = 5,      // cycles from mem_req to first ack
    parameter WRITE_LATENCY = 3,
    parameter RANDOM_GAPS   = 0       // 1 = insert random bubbles mid-burst
) (
    input  logic                  clk,
    input  logic                  rst_n,

    input  logic                  mem_req,
    input  logic                  mem_we,
    input  logic [ADDR_WIDTH-1:0] mem_addr,
    input  logic [DATA_WIDTH-1:0] mem_wdata,
    output reg   [DATA_WIDTH-1:0] mem_rdata,
    output logic                  mem_ack
);

    localparam M_IDLE  = 2'd0;
    localparam M_DELAY = 2'd1;
    localparam M_XFER  = 2'd2;

    // Word-addressed backing store.
    logic [DATA_WIDTH-1:0] mem [0:MEM_WORDS-1];

    logic [1:0]  mstate;
    logic [31:0] base;        // word address of the block being transferred
    logic [31:0] cnt;         // word index within the block
    logic [31:0] delay;
    logic        is_wr;
    logic        gap;

    // ------------------------------------------------------------------
    // Optional bubbles between beats
    // ------------------------------------------------------------------
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n)          gap <= 1'b0;
        else if (RANDOM_GAPS) gap <= ($urandom_range(0, 3) == 0);
        else                 gap <= 1'b0;
    end

    assign mem_ack = (mstate == M_XFER) && !gap;

    // Written as a procedural block rather than a continuous assignment:
    // array word selects with a variable index inside `assign` are a portability
    // wart across simulators, and this form works everywhere.
    always @(*) mem_rdata = mem[base + cnt];

    // ------------------------------------------------------------------
    // Burst engine
    // ------------------------------------------------------------------
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            mstate <= M_IDLE;
            base   <= '0;
            cnt    <= '0;
            delay  <= '0;
            is_wr  <= 1'b0;
        end else begin
            case (mstate)

            M_IDLE: begin
                if (mem_req) begin
                    base   <= mem_addr >> 2;          // byte -> word address
                    is_wr  <= mem_we;
                    delay  <= mem_we ? WRITE_LATENCY : READ_LATENCY;
                    cnt    <= '0;
                    mstate <= M_DELAY;

                    if ((mem_addr >> 2) + BLOCK_WORDS > MEM_WORDS)
                        $fatal(1, "[%0t] main_memory: address 0x%08h out of range",
                               $time, mem_addr);
                end
            end

            M_DELAY: begin
                if (delay == 0) mstate <= M_XFER;
                else            delay  <= delay - 1;
            end

            M_XFER: begin
                if (mem_ack) begin
                    if (is_wr) mem[base + cnt] <= mem_wdata;
                    if (cnt == BLOCK_WORDS - 1) begin
                        cnt    <= '0;
                        mstate <= M_IDLE;
                    end else begin
                        cnt <= cnt + 1;
                    end
                end
            end

            default: mstate <= M_IDLE;

            endcase
        end
    end

    // ------------------------------------------------------------------
    // Backdoor helpers for the scoreboard
    // ------------------------------------------------------------------
    task automatic bd_write(input int unsigned word_addr,
                            input logic [DATA_WIDTH-1:0] data);
        mem[word_addr] = data;
    endtask

    function automatic logic [DATA_WIDTH-1:0] bd_read(input int unsigned word_addr);
        return mem[word_addr];
    endfunction

endmodule
