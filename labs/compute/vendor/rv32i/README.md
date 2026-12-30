# rv32i-core

A single-cycle RISC-V RV32I core in SystemVerilog, verified by
**lock-step against a Python instruction-set simulator**: every retired
instruction is compared record-by-record - PC, instruction, register
writeback, and the data-memory write down to its byte lanes - followed
by a full architectural-state diff.

[![CI](https://github.com/Tomer-Harari/rv32i-core/actions/workflows/ci.yml/badge.svg)](https://github.com/Tomer-Harari/rv32i-core/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)
![Language](https://img.shields.io/badge/RTL-SystemVerilog-orange)

![Architecture](docs/images/architecture.svg)

## What's implemented

The complete RV32I user ISA: LUI, AUIPC, JAL, JALR, all six branches,
all five load and three store widths (aligned), and the full ALU
immediate/register set. FENCE retires as a NOP; ECALL halts the core
(and ends every test program). Traps and misaligned accesses are out of
scope - this is a verification-first core, not a Linux target.

## Verification

Three layers, all lock-stepped against `model/rv32i_model.py`:

```
fibonacci      fib(10) via the mini assembler -> x10 == 55, dmem checked
bubble sort    12 seeded values sorted in data memory
random ISA     ~450 constrained-random instructions per seed: every
               opcode, branches both taken and not taken, JAL/JALR,
               all load/store widths, writes to x0 (discarded - that is
               the test)

TESTS=3 PASS=3 x four seeds  (icarus, cocotb 2.0)
lint: verilator -Wall clean
```

The random generator (`model/genprog.py`) emits only forward control
flow over freshly generated filler instructions, so programs terminate
by construction without a trap model. Test programs are written with a
two-pass mini assembler (`model/asm.py`) that shares its encoders with
the ISS - encoding and semantics live in one file.

The random stream caught a real bug the directed programs missed: SRAI
computed a *logical* shift, because inside `cond ? (sa >>> sh) : (a >>
sh)` the unsigned operand makes the whole expression unsigned and `>>>`
silently degrades. The fix: compute the arithmetic shift in its own
signed continuous assignment before the mux.

## Synthesis

Vivado out-of-context, Zynq-7020:

| LUTs | FFs | BRAM | DSPs | Fmax |
|---|---|---|---|---|
| 1261 | 1056 | 0 | 0 | **~96.7 MHz** (from OOC WNS) |

Fmax here is extrapolated from the slack of an out-of-context run
constrained at 156.25 MHz (the report itself shows that constraint
failing, as expected).

Single-cycle means the whole fetch → decode → ALU → memory → writeback
path is one combinational cone between PC updates - CPI = 1 at the
price of clock rate, and the critical path is exactly that cone (PC to
PC through the branch comparator). Both memories read combinationally
(distributed RAM), which is what makes single-cycle possible at all.

## Usage

```bash
python tb/run.py          # full lock-step regression
```

`tools/gen_program.py` regenerates `rtl/program.mem` (the fibonacci ROM
image used for synthesis); the testbench backdoor-loads its own
programs.

## License

MIT
