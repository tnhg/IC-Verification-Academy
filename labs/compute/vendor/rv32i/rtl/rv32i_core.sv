`timescale 1ns/1ps
// ---------------------------------------------------------------------------
// rv32i_core - single-cycle RV32I integer core
//
// The complete RV32I user ISA: LUI/AUIPC, JAL/JALR, all six branches,
// all load/store widths (aligned), the full ALU immediate/register set.
// FENCE retires as a NOP; ECALL sets the sticky `halted` flag and stops
// the core. Traps and misaligned accesses are out of scope - this is a
// verification-first core, not a Linux target.
//
// Single-cycle means exactly what it says: every retired instruction is
// one clock, CPI = 1, and the whole datapath - fetch, decode, register
// read, ALU, data memory, writeback - is one combinational cone between
// PC updates, trading clock rate for simplicity.
//
// The retire interface exposes everything an ISS needs to lock-step:
// pc, instruction, register writeback (post-x0-masking), and the data
// memory write as {addr, be, wdata} with byte lanes replicated exactly
// the way the memory sees them.
// ---------------------------------------------------------------------------

module rv32i_core (
    input  logic        clk,
    input  logic        rst_n,

    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,

    output logic [31:0] dmem_addr,      // word-aligned
    output logic [31:0] dmem_wdata,     // byte lanes replicated
    output logic [3:0]  dmem_be,
    output logic        dmem_we,
    input  logic [31:0] dmem_rdata,

    output logic        retire_valid,
    output logic [31:0] retire_pc,
    output logic [31:0] retire_instr,
    output logic        rd_we,
    output logic [4:0]  rd_addr,
    output logic [31:0] rd_data,
    output logic        halted
);

    logic [31:0] pc;
    logic [31:0] regs [0:31];

    wire [31:0] instr = imem_rdata;
    assign imem_addr = pc;

    // ------------------------------------------------------------ decode
    wire [6:0] op  = instr[6:0];
    wire [2:0] f3  = instr[14:12];
    wire [6:0] f7  = instr[31:25];
    wire _unused_ok = &{1'b0, f7[6], f7[4:0]};
    wire [4:0] rs1 = instr[19:15];
    wire [4:0] rs2 = instr[24:20];
    wire [4:0] rd  = instr[11:7];

    wire [31:0] imm_i = {{20{instr[31]}}, instr[31:20]};
    wire [31:0] imm_s = {{20{instr[31]}}, instr[31:25], instr[11:7]};
    wire [31:0] imm_b = {{19{instr[31]}}, instr[31], instr[7],
                         instr[30:25], instr[11:8], 1'b0};
    wire [31:0] imm_u = {instr[31:12], 12'b0};
    wire [31:0] imm_j = {{11{instr[31]}}, instr[31], instr[19:12],
                         instr[20], instr[30:21], 1'b0};

    wire is_lui    = (op == 7'h37);
    wire is_auipc  = (op == 7'h17);
    wire is_jal    = (op == 7'h6F);
    wire is_jalr   = (op == 7'h67);
    wire is_branch = (op == 7'h63);
    wire is_load   = (op == 7'h03);
    wire is_store  = (op == 7'h23);
    wire is_alui   = (op == 7'h13);
    wire is_alur   = (op == 7'h33);
    wire is_ecall  = (op == 7'h73);

    wire [31:0] a = (rs1 == 5'd0) ? 32'b0 : regs[rs1];
    wire [31:0] b = (rs2 == 5'd0) ? 32'b0 : regs[rs2];

    // --------------------------------------------------------------- ALU
    wire [31:0] alu_b   = is_alur ? b : imm_i;
    wire [2:0]  alu_f3  = (is_alui || is_alur) ? f3 : 3'b000;
    wire        alu_sub = (is_alur && f7[5]);
    wire        alu_sra = ((is_alur || is_alui) && f7[5] && f3 == 3'b101);
    wire [4:0]  shamt   = is_alur ? b[4:0] : rs2;

    wire signed [31:0] sa = a;
    wire signed [31:0] sb2 = alu_b;

    // computed in its own signed context - inside a ?: with an unsigned
    // operand the whole expression turns unsigned and >>> silently
    // becomes a logical shift
    wire signed [31:0] sra_v = sa >>> shamt;

    logic [31:0] alu_y;
    always_comb begin
        case (alu_f3)
            3'b000: alu_y = alu_sub ? a - alu_b : a + alu_b;
            3'b001: alu_y = a << shamt;
            3'b010: alu_y = {31'b0, sa < sb2};
            3'b011: alu_y = {31'b0, a < alu_b};
            3'b100: alu_y = a ^ alu_b;
            3'b101: alu_y = alu_sra ? sra_v : (a >> shamt);
            3'b110: alu_y = a | alu_b;
            default: alu_y = a & alu_b;
        endcase
    end

    // ---------------------------------------------------------- branches
    wire signed [31:0] sbv = b;
    logic take;
    always_comb begin
        case (f3)
            3'b000: take = (a == b);
            3'b001: take = (a != b);
            3'b100: take = (sa < sbv);
            3'b101: take = (sa >= sbv);
            3'b110: take = (a < b);
            default: take = (a >= b);
        endcase
    end

    // ------------------------------------------------------- data memory
    wire [31:0] ea = a + (is_store ? imm_s : imm_i);
    assign dmem_addr = {ea[31:2], 2'b00};
    assign dmem_we   = is_store && !halted;
    assign dmem_wdata = (f3 == 3'b000) ? {4{b[7:0]}} :
                        (f3 == 3'b001) ? {2{b[15:0]}} : b;
    assign dmem_be = !is_store ? 4'b0 :
                     (f3 == 3'b000) ? (4'b0001 << ea[1:0]) :
                     (f3 == 3'b001) ? (ea[1] ? 4'b1100 : 4'b0011) :
                                      4'b1111;

    // aligned load extraction
    wire [31:0] lsh = dmem_rdata >> {ea[1:0], 3'b000};
    logic [31:0] load_v;
    always_comb begin
        case (f3)
            3'b000: load_v = {{24{lsh[7]}},  lsh[7:0]};
            3'b001: load_v = {{16{lsh[15]}}, lsh[15:0]};
            3'b100: load_v = {24'b0, lsh[7:0]};
            3'b101: load_v = {16'b0, lsh[15:0]};
            default: load_v = lsh;
        endcase
    end

    // --------------------------------------------------------- writeback
    wire [31:0] wb =
        is_lui   ? imm_u :
        is_auipc ? pc + imm_u :
        (is_jal || is_jalr) ? pc + 32'd4 :
        is_load  ? load_v : alu_y;

    wire wb_en = (is_lui || is_auipc || is_jal || is_jalr
                  || is_load || is_alui || is_alur)
                 && (rd != 5'd0) && !halted;

    wire [31:0] next_pc =
        is_jal              ? pc + imm_j :
        is_jalr             ? (a + imm_i) & 32'hFFFFFFFE :
        (is_branch && take) ? pc + imm_b :
                              pc + 32'd4;

    // ------------------------------------------------------------- state
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pc     <= '0;
            halted <= 1'b0;
        end else if (!halted) begin
            pc <= next_pc;
            if (is_ecall)
                halted <= 1'b1;
            if (wb_en)
                regs[rd] <= wb;
        end
    end

    // ------------------------------------------------------------ retire
    assign retire_valid = rst_n && !halted;
    assign retire_pc    = pc;
    assign retire_instr = instr;
    assign rd_we        = wb_en;
    assign rd_addr      = rd;
    assign rd_data      = wb;

endmodule
