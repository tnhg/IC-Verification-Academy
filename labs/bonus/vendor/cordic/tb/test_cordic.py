"""cocotb regression for the pipelined CORDIC.

Bit-exact against the golden model over random rotation and vectoring
operations (interleaved modes in one stream, under gaps and
backpressure), plus mathematical accuracy checks: sin/cos across a full
angle sweep and atan2/magnitude on random vectors, with tight LSB error
bounds against Python's math library.
"""

import math
import os
import sys

import cocotb
from cocotb.triggers import NextTimeStep, ReadOnly, RisingEdge

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
sys.path.insert(0, os.path.dirname(__file__))

from tblib import make_rng, random_backpressure, start_clock_and_reset
from cordic_model import BAM_PI, GAIN, cordic, wrap16

SEED = int(os.environ.get("TB_SEED", "0"))


def s(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


class CordicTb:
    def __init__(self, dut, seed):
        self.dut = dut
        self.rng = make_rng("cordic", seed)
        self.outs = []

    async def start(self):
        d = self.dut
        d.x_in.value = 0
        d.y_in.value = 0
        d.z_in.value = 0
        d.mode_in.value = 0
        await start_clock_and_reset(d, extra_inputs=(
            d.s_valid, d.m_ready))
        cocotb.start_soon(random_backpressure(d, d.m_ready, self.rng))
        cocotb.start_soon(self._monitor())

    async def _monitor(self):
        d = self.dut
        prev = None
        while True:
            await ReadOnly()
            cur = (int(d.m_valid.value), int(d.m_ready.value),
                   int(d.x_out.value), int(d.y_out.value),
                   int(d.z_out.value))
            if prev and prev[0] == 1 and prev[1] == 0:
                assert cur[:1] + cur[2:] == prev[:1] + prev[2:], \
                    "outputs changed during backpressure"
            if cur[0] and cur[1]:
                self.outs.append((s(cur[2], 18), s(cur[3], 18),
                                  s(cur[4], 16)))
            prev = cur
            await NextTimeStep()
            await RisingEdge(d.clk)

    async def send(self, ops, gap_prob=0.25):
        """ops: list of (x, y, z, mode)."""
        d = self.dut
        for x, y, z, m in ops:
            while self.rng.random() < gap_prob:
                d.s_valid.value = 0
                await RisingEdge(d.clk)
            d.x_in.value = x & 0xFFFF
            d.y_in.value = y & 0xFFFF
            d.z_in.value = z & 0xFFFF
            d.mode_in.value = m
            d.s_valid.value = 1
            while True:
                await ReadOnly()
                acc = bool(d.s_ready.value)
                await NextTimeStep()
                await RisingEdge(d.clk)
                if acc:
                    break
        d.s_valid.value = 0
        for _ in range(40):
            await RisingEdge(d.clk)

    async def wait_outs(self, n, timeout=5000):
        for _ in range(timeout):
            if len(self.outs) >= n:
                return
            await RisingEdge(self.dut.clk)
        raise AssertionError(f"timeout: {len(self.outs)}/{n} results")


@cocotb.test()
async def mixed_ops_bit_exact(dut):
    """300 random operations, rotation and vectoring interleaved in one
    stream: every result bit-exact vs the model."""
    tb = CordicTb(dut, SEED)
    await tb.start()
    rng = tb.rng
    ops = []
    for _ in range(300):
        m = rng.randrange(2)
        ops.append((rng.randint(-30000, 30000), rng.randint(-30000, 30000),
                    rng.randint(-32768, 32767), m))
    await tb.send(ops)
    await tb.wait_outs(len(ops))
    exp = [cordic(x, y, z, bool(m)) for x, y, z, m in ops]
    assert tb.outs == exp, (
        f"first diff at {next(i for i,(a,b) in enumerate(zip(tb.outs, exp)) if a != b)}")


@cocotb.test()
async def sincos_accuracy_sweep(dut):
    """Full-circle sweep in rotation mode: sin/cos within 8 LSB of math.*
    at Q1.14 amplitude. The bound is dominated by the floor-rounding bias
    of the arithmetic shifts (~ITER/2 LSB for a truncating CORDIC), plus
    the quantized K^-1 seed - the documented trade-off of the
    rounding-free datapath."""
    tb = CordicTb(dut, SEED + 1)
    await tb.start()
    amp = 1 << 14
    x0 = round(amp / GAIN)
    angles = list(range(-32768, 32768, 257))
    ops = [(x0, 0, a, 0) for a in angles]
    await tb.send(ops, gap_prob=0.1)
    await tb.wait_outs(len(ops))

    worst = 0
    for a, (c_got, s_got, _) in zip(angles, tb.outs):
        rad = a / BAM_PI * math.pi
        worst = max(worst,
                    abs(c_got - amp * math.cos(rad)),
                    abs(s_got - amp * math.sin(rad)))
    assert worst <= 8, f"worst sin/cos error {worst:.1f} LSB > 8"


@cocotb.test()
async def vectoring_accuracy(dut):
    """Random vectors: K-compensated magnitude within 0.1% and angle
    within 6 BAM LSB (~0.03 deg) of atan2 - looser for small vectors,
    where the truncating shifts weigh more."""
    tb = CordicTb(dut, SEED + 2)
    await tb.start()
    rng = tb.rng
    vecs = []
    while len(vecs) < 150:
        x, y = rng.randint(-30000, 30000), rng.randint(-30000, 30000)
        if math.hypot(x, y) > 2000:
            vecs.append((x, y))
    ops = [(x, y, 0, 1) for x, y in vecs]
    await tb.send(ops, gap_prob=0.1)
    await tb.wait_outs(len(ops))

    for (x, y), (m_got, y_res, z_got) in zip(vecs, tb.outs):
        mag = math.hypot(x, y)
        assert abs(m_got / GAIN - mag) <= max(4, 0.001 * mag), \
            f"magnitude error for ({x},{y})"
        ang_bam = math.atan2(y, x) / math.pi * BAM_PI
        err = abs(wrap16(round(ang_bam) - z_got))
        assert err <= 6, f"angle error {err} BAM LSB for ({x},{y})"
