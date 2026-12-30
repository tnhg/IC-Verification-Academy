"""Lock-step verification of the RV32I core against the ISS.

Every test loads a program into the instruction memory by backdoor,
zeroes the data memory and register file to match the ISS reset state,
runs to the ECALL halt, and compares the complete retire trace - pc,
instruction, register writeback, and data-memory write (address, byte
enables, replicated lanes) - record by record. Then the final register
file and every data word the ISS touched are compared as well.

Programs: fibonacci and bubble sort from the mini assembler, plus a
constrained-random stream covering the whole ISA (seeded via TB_SEED).
"""

import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import NextTimeStep, ReadOnly, RisingEdge

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))

from asm import bubble_sort, fibonacci
from genprog import random_program
from rv32i_model import Iss, encode
from tblib import make_rng

SEED = int(os.environ.get("TB_SEED", "0"))
ECALL = encode("ecall")


async def run_program(dut, words, max_cycles=20000):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    for i in range(1024):
        dut.imem[i].value = words[i] if i < len(words) else ECALL
        dut.dmem[i].value = 0
    for r in range(32):
        dut.u_core.regs[r].value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst_n.value = 1

    trace = []
    for _ in range(max_cycles):
        await ReadOnly()
        if int(dut.halted.value):
            break
        if int(dut.retire_valid.value):
            rd_we = int(dut.rd_we.value)
            mem_we = int(dut.dmem_we.value)
            trace.append((
                int(dut.retire_pc.value), int(dut.retire_instr.value),
                rd_we,
                int(dut.rd_addr.value) if rd_we else 0,
                int(dut.rd_data.value) if rd_we else 0,
                mem_we,
                int(dut.dmem_addr.value) if mem_we else 0,
                int(dut.dmem_be.value) if mem_we else 0,
                int(dut.dmem_wdata.value) if mem_we else 0,
            ))
        await NextTimeStep()
        await RisingEdge(dut.clk)
    else:
        raise AssertionError("core did not halt")
    return trace


async def check_program(dut, words):
    iss = Iss(words)
    exp = [r.tup() for r in iss.run()]
    got = await run_program(dut, words)
    assert len(got) == len(exp), f"retired {len(got)} vs {len(exp)}"
    for k, (g, e) in enumerate(zip(got, exp)):
        assert g == e, (
            f"retire {k}: pc={e[0]:08x} instr={e[1]:08x}\n"
            f"  rtl {g}\n  iss {e}")
    # architectural state after halt
    for r in range(32):
        rv = int(dut.u_core.regs[r].value)
        assert rv == iss.x[r], f"x{r}: rtl {rv:08x} iss {iss.x[r]:08x}"
    for w in range(1024):
        mv = int(dut.dmem[w].value)
        ev = int.from_bytes(iss.mem[4 * w:4 * w + 4], "little")
        assert mv == ev, f"dmem[{w:#x}]: rtl {mv:08x} iss {ev:08x}"
    return iss


@cocotb.test()
async def fibonacci_runs(dut):
    """fib(10) through the assembler: trace-exact and the right answer."""
    iss = await check_program(dut, fibonacci(10))
    assert iss.x[10] == 55
    assert int.from_bytes(iss.mem[0x100:0x104], "little") == 55


@cocotb.test()
async def bubble_sort_runs(dut):
    """Sort 12 seeded values in data memory, verify order and trace."""
    rng = make_rng("rv32i-sort", SEED)
    vals = [rng.randrange(0, 0x7FF) for _ in range(12)]
    await check_program(dut, bubble_sort(vals))
    got = [int(dut.dmem[0x200 // 4 + i].value) for i in range(len(vals))]
    assert got == sorted(vals)


@cocotb.test()
async def random_lockstep(dut):
    """~450 constrained-random instructions covering the full ISA:
    forward branches taken and not taken, JAL/JALR, every load/store
    width, x0-discard writes - all lock-stepped against the ISS."""
    rng = make_rng("rv32i-rand", SEED)
    await check_program(dut, random_program(rng, n=450))
