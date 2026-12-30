`timescale 1ns / 1ps
// Three short programs with independently hand-encoded instructions.
// The checks intentionally do not import the upstream assembler or ISS.
module directed;
    reg clk = 0, rst_n = 1;
    always #5 clk = ~clk;
    wire retire_valid, rd_we, dmem_we, halted;
    wire [31:0] retire_pc, retire_instr, rd_data, dmem_addr, dmem_wdata;
    wire [4:0] rd_addr;
    wire [3:0] dmem_be;
    rv32i_soc dut (.*);
    reg [31:0] program_word [0:8];
    integer i, n;
    reg probe_reset, probe_bytes, observe;

    // Sample the retiring instruction before the register and RAM updates.
    // A disabled write port can have arbitrary data, so check enables first.
    task automatic step(input integer k, input [4:0] rd, input [31:0] value,
                        input [3:0] mask, input [31:0] store_data);
        begin
            @(posedge clk);
            if (halted !== 0 || retire_valid !== 1 || retire_pc !== 4*k ||
                retire_instr !== program_word[k])
                $fatal(1, "RETIRE_MISMATCH index=%0d pc=%08h instr=%08h", k, retire_pc, retire_instr);
            if (rd_we !== (rd != 0) || dmem_we !== (mask != 0))
                $fatal(1, "ENABLE_MISMATCH index=%0d rd_we=%b dmem_we=%b", k, rd_we, dmem_we);
            if (rd != 0) begin
                $display("RETIRE pc=%08h instr=%08h x%0d=%08h", retire_pc, retire_instr, rd_addr, rd_data);
                if (rd_addr !== rd || rd_data !== value)
                    $fatal(1, "WRITEBACK pc=%08h x%0d expected=%08h got=%08h",
                           retire_pc, rd, value, rd_data);
            end else if (mask != 0) begin
                $display("STORE pc=%08h addr=%08h mask=%04b data=%08h", retire_pc, dmem_addr, dmem_be, dmem_wdata);
                if (dmem_addr !== 0 || dmem_be !== mask || dmem_wdata !== store_data)
                    $fatal(1, "STORE_MISMATCH index=%0d", k);
            end else $display("RETIRE pc=%08h instr=%08h no_write", retire_pc, retire_instr);
            @(negedge clk);
            if (rd != 0 && dut.u_core.regs[rd] !== value) $fatal(1, "REG_MISMATCH index=%0d", k);
            if (dut.u_core.regs[0] !== 0) $fatal(1, "X0_CHANGED index=%0d", k);
        end
    endtask

    initial begin
        probe_reset = $test$plusargs("reset");
        probe_bytes = $test$plusargs("bytes");
        observe = probe_reset && $test$plusargs("observe");
        #1 rst_n = 0;  // Explicit reset edge after time-zero ROM initialization.
        if (probe_reset) begin
            program_word[0] = 32'h00002023;  // sw x0,0(x0)
            n = 1;
        end else if (probe_bytes) begin
            program_word[0] = 32'hf8000093;  // addi x1,x0,-128
            program_word[1] = 32'h001000a3;  // sb x1,1(x0)
            program_word[2] = 32'h00100103;  // lb x2,1(x0)
            program_word[3] = 32'h00104183;  // lbu x3,1(x0)
            program_word[4] = 32'h00101123;  // sh x1,2(x0)
            program_word[5] = 32'h00201203;  // lh x4,2(x0)
            program_word[6] = 32'h00205283;  // lhu x5,2(x0)
            program_word[7] = 32'h00002303;  // lw x6,0(x0)
            n = 8;
        end else begin
            program_word[0] = 32'hff800093;  // addi x1,x0,-8
            program_word[1] = 32'h4020d113;  // srai x2,x1,2
            program_word[2] = 32'h0020d193;  // srli x3,x1,2
            program_word[3] = 32'h00700013;  // addi x0,x0,7 (discard)
            program_word[4] = 32'h00010233;  // add x4,x2,x0
            n = 5;
        end
        program_word[n] = 32'h00000073;      // ecall
        for (i = 0; i <= n; i = i + 1) dut.imem[i] = program_word[i];
        for (i = 0; i < 32; i = i + 1) dut.u_core.regs[i] = 0;
        dut.dmem[0] = 32'h12345678;
        dut.dmem[1] = 32'hcafebabe;
        repeat (3) begin
            @(negedge clk);
            if (retire_valid !== 0) $fatal(1, "RESET_RETIRE");
            if (observe) begin
                if (dmem_we !== 1 || dut.dmem[0] !== 0) $fatal(1, "BASELINE_NOT_REPRODUCED");
            end else if (dmem_we !== 0 || rd_we !== 0 || dut.dmem[0] !== 32'h12345678)
                $fatal(1, "RESET_WRITE dmem_we=%b rd_we=%b word=%08h", dmem_we, rd_we, dut.dmem[0]);
        end
        if (probe_reset) $display("RESET valid=%b dmem_we=%b word=%08h", retire_valid, dmem_we, dut.dmem[0]);
        rst_n = 1;
        if (probe_reset) begin
            step(0, 0, 0, 4'b1111, 0);
            if (dut.dmem[0] !== 0) $fatal(1, "MISSING_STORE_AFTER_RESET");
        end else if (probe_bytes) begin
            step(0, 1, 32'hffffff80, 0, 0);
            step(1, 0, 0, 4'b0010, 32'h80808080);
            if (dut.dmem[0] !== 32'h12348078) $fatal(1, "BYTE_LANES");
            step(2, 2, 32'hffffff80, 0, 0);
            step(3, 3, 32'h00000080, 0, 0);
            step(4, 0, 0, 4'b1100, 32'hff80ff80);
            if (dut.dmem[0] !== 32'hff808078) $fatal(1, "HALFWORD_LANES");
            step(5, 4, 32'hffffff80, 0, 0);
            step(6, 5, 32'h0000ff80, 0, 0);
            step(7, 6, 32'hff808078, 0, 0);
        end else begin
            step(0, 1, 32'hfffffff8, 0, 0);
            step(1, 2, 32'hfffffffe, 0, 0);
            step(2, 3, 32'h3ffffffe, 0, 0);
            step(3, 0, 0, 0, 0);
            step(4, 4, 32'hfffffffe, 0, 0);
        end
        step(n, 0, 0, 0, 0);
        repeat (3) begin
            if ({halted, retire_valid, rd_we, dmem_we} !== 4'b1000) $fatal(1, "BAD_HALT");
            if (dut.dmem[1] !== 32'hcafebabe) $fatal(1, "NEIGHBOR_CHANGED");
            @(negedge clk);
        end
        if (observe) $display("OBSERVED store during reset before first retire");
        else if (probe_reset) $display("RESET PASS preserved=12345678 released=00000000");
        else if (probe_bytes) $display("LANES PASS masks=0010,1100 word=ff808078");
        else $display("SHIFT PASS srai=fffffffe srli=3ffffffe x0=00000000");
        $finish;
    end
endmodule
