"""RV32I instruction encoders and a bit-exact ISS (golden model).

The ISS executes the same architectural contract the RTL implements:
the full RV32I user ISA minus traps - FENCE retires as a NOP, ECALL
halts, misaligned accesses are unsupported (the generators never emit
them). Every retired instruction produces a trace record the testbench
compares against the core's retire interface field by field.
"""

from __future__ import annotations

M32 = 0xFFFFFFFF


def _s32(v: int) -> int:
    v &= M32
    return v - 0x100000000 if v & 0x80000000 else v


# ------------------------------------------------------------- encoders
def _r(f7, rs2, rs1, f3, rd, op):
    return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def _i(imm, rs1, f3, rd, op):
    return ((imm & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def _s(imm, rs2, rs1, f3, op):
    imm &= 0xFFF
    return ((imm >> 5) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) \
        | ((imm & 0x1F) << 7) | op


def _b(imm, rs2, rs1, f3):
    imm &= 0x1FFF
    return (((imm >> 12) & 1) << 31) | (((imm >> 5) & 0x3F) << 25) \
        | (rs2 << 20) | (rs1 << 15) | (f3 << 12) \
        | (((imm >> 1) & 0xF) << 8) | (((imm >> 11) & 1) << 7) | 0x63


def _j(imm, rd):
    imm &= 0x1FFFFF
    return (((imm >> 20) & 1) << 31) | (((imm >> 1) & 0x3FF) << 21) \
        | (((imm >> 11) & 1) << 20) | (((imm >> 12) & 0xFF) << 12) \
        | (rd << 7) | 0x6F


ENC = {
    "lui":   lambda rd, imm: ((imm & 0xFFFFF) << 12) | (rd << 7) | 0x37,
    "auipc": lambda rd, imm: ((imm & 0xFFFFF) << 12) | (rd << 7) | 0x17,
    "jal":   lambda rd, off: _j(off, rd),
    "jalr":  lambda rd, rs1, off: _i(off, rs1, 0, rd, 0x67),
    "beq":   lambda rs1, rs2, off: _b(off, rs2, rs1, 0),
    "bne":   lambda rs1, rs2, off: _b(off, rs2, rs1, 1),
    "blt":   lambda rs1, rs2, off: _b(off, rs2, rs1, 4),
    "bge":   lambda rs1, rs2, off: _b(off, rs2, rs1, 5),
    "bltu":  lambda rs1, rs2, off: _b(off, rs2, rs1, 6),
    "bgeu":  lambda rs1, rs2, off: _b(off, rs2, rs1, 7),
    "lb":    lambda rd, rs1, off: _i(off, rs1, 0, rd, 0x03),
    "lh":    lambda rd, rs1, off: _i(off, rs1, 1, rd, 0x03),
    "lw":    lambda rd, rs1, off: _i(off, rs1, 2, rd, 0x03),
    "lbu":   lambda rd, rs1, off: _i(off, rs1, 4, rd, 0x03),
    "lhu":   lambda rd, rs1, off: _i(off, rs1, 5, rd, 0x03),
    "sb":    lambda rs2, rs1, off: _s(off, rs2, rs1, 0, 0x23),
    "sh":    lambda rs2, rs1, off: _s(off, rs2, rs1, 1, 0x23),
    "sw":    lambda rs2, rs1, off: _s(off, rs2, rs1, 2, 0x23),
    "addi":  lambda rd, rs1, imm: _i(imm, rs1, 0, rd, 0x13),
    "slti":  lambda rd, rs1, imm: _i(imm, rs1, 2, rd, 0x13),
    "sltiu": lambda rd, rs1, imm: _i(imm, rs1, 3, rd, 0x13),
    "xori":  lambda rd, rs1, imm: _i(imm, rs1, 4, rd, 0x13),
    "ori":   lambda rd, rs1, imm: _i(imm, rs1, 6, rd, 0x13),
    "andi":  lambda rd, rs1, imm: _i(imm, rs1, 7, rd, 0x13),
    "slli":  lambda rd, rs1, sh: _r(0x00, sh, rs1, 1, rd, 0x13),
    "srli":  lambda rd, rs1, sh: _r(0x00, sh, rs1, 5, rd, 0x13),
    "srai":  lambda rd, rs1, sh: _r(0x20, sh, rs1, 5, rd, 0x13),
    "add":   lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 0, rd, 0x33),
    "sub":   lambda rd, rs1, rs2: _r(0x20, rs2, rs1, 0, rd, 0x33),
    "sll":   lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 1, rd, 0x33),
    "slt":   lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 2, rd, 0x33),
    "sltu":  lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 3, rd, 0x33),
    "xor":   lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 4, rd, 0x33),
    "srl":   lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 5, rd, 0x33),
    "sra":   lambda rd, rs1, rs2: _r(0x20, rs2, rs1, 5, rd, 0x33),
    "or":    lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 6, rd, 0x33),
    "and":   lambda rd, rs1, rs2: _r(0x00, rs2, rs1, 7, rd, 0x33),
    "fence": lambda: 0x0000000F,
    "ecall": lambda: 0x00000073,
    "nop":   lambda: _i(0, 0, 0, 0, 0x13),
}


def encode(mn, *args):
    return ENC[mn](*args)


# ------------------------------------------------------------------ ISS
class Retire:
    __slots__ = ("pc", "instr", "rd_we", "rd", "rd_val",
                 "mem_we", "mem_addr", "mem_be", "mem_wdata")

    def __init__(self, pc, instr):
        self.pc, self.instr = pc, instr
        self.rd_we, self.rd, self.rd_val = 0, 0, 0
        self.mem_we, self.mem_addr, self.mem_be, self.mem_wdata = 0, 0, 0, 0

    def tup(self):
        return (self.pc, self.instr, self.rd_we, self.rd, self.rd_val,
                self.mem_we, self.mem_addr, self.mem_be, self.mem_wdata)


class Iss:
    """dmem is DMEM_BYTES of little-endian RAM, zero-initialized -
    exactly like the testbench initializes the RTL's memory."""

    DMEM_BYTES = 4096

    def __init__(self, program):
        self.prog = list(program)
        self.pc = 0
        self.x = [0] * 32
        self.mem = bytearray(self.DMEM_BYTES)
        self.halted = False

    def _rd(self, r: Retire, rd, val):
        val &= M32
        if rd != 0:                       # x0 writes vanish, exactly as
            self.x[rd] = val              # the core reports them
            r.rd_we, r.rd, r.rd_val = 1, rd, val

    def _ld(self, addr, n):
        a = addr % self.DMEM_BYTES
        return int.from_bytes(self.mem[a:a + n], "little")

    def step(self) -> Retire | None:
        if self.halted:
            return None
        instr = self.prog[self.pc >> 2]
        r = Retire(self.pc, instr)
        op = instr & 0x7F
        rd = (instr >> 7) & 0x1F
        f3 = (instr >> 12) & 7
        rs1 = (instr >> 15) & 0x1F
        rs2v = self.x[(instr >> 20) & 0x1F]
        rs1v = self.x[rs1]
        f7 = instr >> 25
        imm_i = _s32((instr >> 20) | (0xFFFFF000 if instr & 0x80000000 else 0))
        next_pc = (self.pc + 4) & M32

        if op == 0x37:                                     # LUI
            self._rd(r, rd, instr & 0xFFFFF000)
        elif op == 0x17:                                   # AUIPC
            self._rd(r, rd, self.pc + (instr & 0xFFFFF000))
        elif op == 0x6F:                                   # JAL
            off = _s32((((instr >> 31) & 1) << 20) | (((instr >> 12) & 0xFF) << 12)
                       | (((instr >> 20) & 1) << 11) | (((instr >> 21) & 0x3FF) << 1)
                       | (0xFFE00000 if instr & 0x80000000 else 0))
            self._rd(r, rd, self.pc + 4)
            next_pc = (self.pc + off) & M32
        elif op == 0x67:                                   # JALR
            t = (rs1v + imm_i) & M32 & ~1
            self._rd(r, rd, self.pc + 4)
            next_pc = t
        elif op == 0x63:                                   # branches
            off = _s32((((instr >> 31) & 1) << 12) | (((instr >> 7) & 1) << 11)
                       | (((instr >> 25) & 0x3F) << 5) | (((instr >> 8) & 0xF) << 1)
                       | (0xFFFFE000 if instr & 0x80000000 else 0))
            a, b = rs1v, rs2v
            sa, sb = _s32(a), _s32(b)
            take = {0: a == b, 1: a != b, 4: sa < sb,
                    5: sa >= sb, 6: a < b, 7: a >= b}[f3]
            if take:
                next_pc = (self.pc + off) & M32
        elif op == 0x03:                                   # loads
            addr = (rs1v + imm_i) & M32
            if f3 == 0:
                v = self._ld(addr, 1)
                v |= 0xFFFFFF00 if v & 0x80 else 0
            elif f3 == 1:
                v = self._ld(addr, 2)
                v |= 0xFFFF0000 if v & 0x8000 else 0
            elif f3 == 2:
                v = self._ld(addr, 4)
            elif f3 == 4:
                v = self._ld(addr, 1)
            else:
                v = self._ld(addr, 2)
            self._rd(r, rd, v)
        elif op == 0x23:                                   # stores
            off = _s32(((instr >> 25) << 5) | ((instr >> 7) & 0x1F)
                       | (0xFFFFF000 if instr & 0x80000000 else 0))
            addr = (rs1v + off) & M32
            a = addr % self.DMEM_BYTES
            lane = addr & 3
            if f3 == 0:
                self.mem[a] = rs2v & 0xFF
                r.mem_be = 1 << lane
                r.mem_wdata = (rs2v & 0xFF) * 0x01010101
            elif f3 == 1:
                self.mem[a:a + 2] = (rs2v & 0xFFFF).to_bytes(2, "little")
                r.mem_be = 0x3 << lane
                r.mem_wdata = (rs2v & 0xFFFF) * 0x00010001
            else:
                self.mem[a:a + 4] = (rs2v & M32).to_bytes(4, "little")
                r.mem_be = 0xF
                r.mem_wdata = rs2v & M32
            r.mem_we = 1
            r.mem_addr = addr & ~3 & M32
        elif op == 0x13:                                   # ALU immediate
            sh = (instr >> 20) & 0x1F
            v = {0: rs1v + imm_i,
                 2: int(_s32(rs1v) < imm_i),
                 3: int(rs1v < (imm_i & M32)),
                 4: rs1v ^ (imm_i & M32),
                 6: rs1v | (imm_i & M32),
                 7: rs1v & (imm_i & M32),
                 1: rs1v << sh,
                 5: (rs1v >> sh) if f7 != 0x20 else (_s32(rs1v) >> sh)}[f3]
            self._rd(r, rd, v)
        elif op == 0x33:                                   # ALU register
            sh = rs2v & 0x1F
            v = {(0, 0x00): rs1v + rs2v,
                 (0, 0x20): rs1v - rs2v,
                 (1, 0x00): rs1v << sh,
                 (2, 0x00): int(_s32(rs1v) < _s32(rs2v)),
                 (3, 0x00): int(rs1v < rs2v),
                 (4, 0x00): rs1v ^ rs2v,
                 (5, 0x00): rs1v >> sh,
                 (5, 0x20): _s32(rs1v) >> sh,
                 (6, 0x00): rs1v | rs2v,
                 (7, 0x00): rs1v & rs2v}[(f3, f7)]
            self._rd(r, rd, v)
        elif op == 0x0F:                                   # FENCE = NOP
            pass
        elif op == 0x73:                                   # ECALL = halt
            self.halted = True
            return r
        else:
            raise ValueError(f"illegal instr {instr:08x} at {self.pc:08x}")

        self.pc = next_pc
        return r

    def run(self, max_steps=100000):
        trace = []
        for _ in range(max_steps):
            r = self.step()
            if r is None:
                break
            trace.append(r)
            if self.halted:
                break
        else:
            raise RuntimeError("program did not halt")
        return trace
