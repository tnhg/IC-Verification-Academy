"""Independent directed tests. The RTL default is 14 iterations plus one fold stage."""
import math

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

from cordic_model import GAIN, cordic

DEPTH = 15
ANGLES = (-32768, -32767, -16385, -16384, -16383, -1, 0, 1,
          16383, 16384, 16385, 32767)


def drive(dut, tx, ready):
    x, y, z, mode = tx if tx is not None else (0, 0, 0, 0)
    dut.s_valid.value = int(tx is not None)
    dut.m_ready.value = ready
    dut.x_in.value = x & 0xFFFF
    dut.y_in.value = y & 0xFFFF
    dut.z_in.value = z & 0xFFFF
    dut.mode_in.value = mode


def signed(signal):
    value, bits = int(signal.value), len(signal)
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


def observed(dut):
    return tuple(signed(pin) for pin in (dut.x_out, dut.y_out, dut.z_out))


async def reset(dut):
    dut.rst_n.value = 0
    drive(dut, None, 0)
    cocotb.start_soon(Clock(dut.clk, 10, units="ns").start())
    for _ in range(3):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1


@cocotb.test()
async def fold_and_stall(dut):
    """Check the exact valid pipeline, boundary angles and a forced 8-cycle stall."""
    await reset(dut)
    amplitude = 1 << 14
    x0 = round(amplitude / GAIN)
    rotations = [(x0, 0, angle, 0) for angle in ANGLES]
    vectors = [(x, y, 0, 1) for x in (-32768, 0, 32767)
               for y in (-32768, 0, 32767) if (x, y) != (0, 0)]
    items = rotations + vectors
    pipe = [None] * DEPTH
    accepted = received = stalled = 0
    held = None
    worst = 0
    for tick in range(64):
        # Drive at the falling edge. Read settled values before the next rising edge.
        ready = int(not (DEPTH <= tick < DEPTH + 8))
        curr = items[accepted] if accepted < len(items) else None
        drive(dut, curr, ready)
        await ReadOnly()
        assert int(dut.s_ready.value) == ready, "Unexpected upstream ready"
        assert int(dut.m_valid.value) == (pipe[-1] is not None), f"VALID mismatch on tick {tick}"
        if pipe[-1] is not None:
            got = observed(dut)
            if held is not None:
                assert got == held, "Output changed under backpressure"
            if not ready:
                held = got
                stalled += 1
            else:
                want = cordic(*pipe[-1])
                assert got == want, f"POSITION_MISMATCH id={received} got={got} expected={want}"
                if received < len(rotations):
                    angle = pipe[-1][2] * math.pi / 32768
                    worst = max(worst, abs(got[0] - amplitude * math.cos(angle)),
                                abs(got[1] - amplitude * math.sin(angle)))
                if received in (0, 3, 8, 9, 12, 19):
                    dut._log.info("TRACE tick=%d id=%d input=%s output=%s", tick, received, pipe[-1], got)
                received += 1
                held = None
        if ready:
            pipe = [curr] + pipe[:-1]
            accepted += int(curr is not None)
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
    assert accepted == received == len(items) == 20 and stalled == 8
    assert not any(pipe) and worst <= 8, f"Unflushed pipeline or sin/cos error {worst}"
    dut._log.info("BOUNDARY PASS accepted=20 received=20 stalled=8 worst_sincos=%.4f LSB", worst)


@cocotb.test()
async def reset_while_full(dut):
    """Reset between clock edges while a valid result is stalled; only a fresh marker may exit."""
    await reset(dut)
    for i in range(DEPTH):
        drive(dut, (14000, i, 12 * i, i & 1), 1)
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
    drive(dut, None, 0)
    await Timer(1, units="ns")
    assert int(dut.m_valid.value) == 1
    dut.rst_n.value = 0
    await Timer(1, units="ns")
    assert int(dut.m_valid.value) == 0 and observed(dut) == (0, 0, 0)
    await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    marker = (-17389, 32767, 0, 1)
    for tick in range(2 * DEPTH + 1):
        drive(dut, marker if tick == 0 else None, 1)
        await ReadOnly()
        assert int(dut.m_valid.value) == int(tick == DEPTH), f"Stale or missing output at tick {tick}"
        if tick == DEPTH:
            assert observed(dut) == cordic(*marker)
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
    dut._log.info("FLUSH PASS discarded=15 new=1 latency=15")
