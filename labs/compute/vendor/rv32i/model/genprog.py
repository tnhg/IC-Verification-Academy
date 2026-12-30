"""Constrained-random RV32I program generator.

Emits every instruction in the ISA with two structural constraints that
keep programs self-checking without a trap model: control flow only
jumps forward over freshly emitted filler instructions (so programs
always terminate), and memory ops go through x3, pinned to a safe dmem
window with width-aligned offsets. x0 is a legal destination - silently
discarding those writes is exactly the behavior under test.
"""

from rv32i_model import encode

ALU_R = ["add", "sub", "sll", "slt", "sltu", "xor", "srl", "sra", "or", "and"]
ALU_I = ["addi", "slti", "sltiu", "xori", "ori", "andi"]
SHIFT_I = ["slli", "srli", "srai"]
LOADS = [("lb", 1), ("lh", 2), ("lw", 4), ("lbu", 1), ("lhu", 2)]
STORES = [("sb", 1), ("sh", 2), ("sw", 4)]

REGS = [r for r in range(16) if r != 3]     # x3 = memory base, pinned


def _filler(rng):
    mn = rng.choice(ALU_I + SHIFT_I)
    rd, rs1 = rng.choice(REGS), rng.randrange(16)
    v = rng.randrange(32) if mn in SHIFT_I else rng.randint(-2048, 2047)
    return encode(mn, rd, rs1, v)


def random_program(rng, n=400):
    prog = [encode("addi", 3, 0, 512)]
    for r in range(4, 16):
        prog.append(encode("lui", r, rng.randrange(1 << 20)))
        prog.append(encode("addi", r, r, rng.randint(-2048, 2047)))

    while len(prog) < n:
        p = rng.random()
        if p < 0.30:
            prog.append(encode(rng.choice(ALU_R), rng.choice(REGS),
                               rng.randrange(16), rng.randrange(16)))
        elif p < 0.55:
            prog.append(_filler(rng))
        elif p < 0.60:
            mn = rng.choice(["lui", "auipc"])
            prog.append(encode(mn, rng.choice(REGS), rng.randrange(1 << 20)))
        elif p < 0.75:
            mn, w = rng.choice(LOADS)
            off = rng.randrange(0, 1024 // w) * w
            prog.append(encode(mn, rng.choice(REGS), 3, off))
        elif p < 0.85:
            mn, w = rng.choice(STORES)
            off = rng.randrange(0, 1024 // w) * w
            prog.append(encode(mn, rng.randrange(16), 3, off))
        elif p < 0.95:
            mn = rng.choice(["beq", "bne", "blt", "bge", "bltu", "bgeu"])
            k = rng.randint(1, 3)
            prog.append(encode(mn, rng.randrange(16), rng.randrange(16),
                               4 * (k + 1)))
            for _ in range(k):
                prog.append(_filler(rng))
        elif p < 0.98:
            k = rng.randint(1, 3)
            prog.append(encode("jal", rng.choice(REGS), 4 * (k + 1)))
            for _ in range(k):
                prog.append(_filler(rng))
        elif p < 0.99:
            k = rng.randint(1, 2)
            prog.append(encode("auipc", 5, 0))
            prog.append(encode("jalr", rng.choice(REGS), 5, 8 + 4 * k))
            for _ in range(k):
                prog.append(_filler(rng))
        else:
            prog.append(encode("fence"))

    prog.append(encode("ecall"))
    return prog
