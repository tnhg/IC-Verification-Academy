`timescale 1ns/1ps
// ---------------------------------------------------------------------------
// rv32i_soc - the core plus 4 KB instruction ROM and 4 KB data RAM
//
// Both memories are combinational-read (distributed RAM), which is what
// "single-cycle" requires: fetch, load and writeback all happen inside
// one clock. The instruction ROM initializes from program.mem (the
// fibonacci test program by default - tools/gen_program.py regenerates
// it); the testbench backdoor-loads its own programs and zeroes the
// data RAM to match the ISS reset state.
// ---------------------------------------------------------------------------

module rv32i_soc (
    input  logic clk,
    input  logic rst_n,

    output logic        retire_valid,
    output logic [31:0] retire_pc,
    output logic [31:0] retire_instr,
    output logic        rd_we,
    output logic [4:0]  rd_addr,
    output logic [31:0] rd_data,
    output logic        dmem_we,
    output logic [31:0] dmem_addr,
    output logic [3:0]  dmem_be,
    output logic [31:0] dmem_wdata,
    output logic        halted
);

`ifndef PROGRAM_FILE
`define PROGRAM_FILE "program.mem"
`endif

    logic [31:0] imem [0:1023];
    logic [31:0] dmem [0:1023];

    initial $readmemh(`PROGRAM_FILE, imem);

    logic [31:0] imem_addr, imem_rdata, dmem_rdata;
    wire _unused_ok = &{1'b0, imem_addr[31:12], imem_addr[1:0],
                        dmem_addr[31:12], dmem_addr[1:0]};

    assign imem_rdata = imem[imem_addr[11:2]];
    assign dmem_rdata = dmem[dmem_addr[11:2]];

    always_ff @(posedge clk) begin
        if (dmem_we) begin
            if (dmem_be[0]) dmem[dmem_addr[11:2]][7:0]   <= dmem_wdata[7:0];
            if (dmem_be[1]) dmem[dmem_addr[11:2]][15:8]  <= dmem_wdata[15:8];
            if (dmem_be[2]) dmem[dmem_addr[11:2]][23:16] <= dmem_wdata[23:16];
            if (dmem_be[3]) dmem[dmem_addr[11:2]][31:24] <= dmem_wdata[31:24];
        end
    end

    rv32i_core u_core (
        .clk(clk), .rst_n(rst_n),
        .imem_addr(imem_addr), .imem_rdata(imem_rdata),
        .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata),
        .dmem_be(dmem_be), .dmem_we(dmem_we), .dmem_rdata(dmem_rdata),
        .retire_valid(retire_valid), .retire_pc(retire_pc),
        .retire_instr(retire_instr),
        .rd_we(rd_we), .rd_addr(rd_addr), .rd_data(rd_data),
        .halted(halted)
    );

endmodule
