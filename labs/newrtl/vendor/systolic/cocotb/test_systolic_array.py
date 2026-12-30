"""cocotb tests for systolic_array.v: drive randomized weight matrices
and activation streams through the DUT, compare bit-exact against
model.golden_model. Also a directed test with a small, hand-computable
matrix so a failure there is easy to debug by hand before ever looking
at a randomized failure.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "model"))

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge

from golden_model import N, systolic_matmul, to_q88, weight_load_beats

from axi_helpers import collect_axi_stream, pack_lanes, send_axi_stream, unpack_lanes_signed

CLK_PERIOD_NS = 10


async def reset_dut(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, unit="ns").start())
    dut.rst.value = 1
    dut.s_axis_weight_tvalid.value = 0
    dut.s_axis_weight_tlast.value = 0
    dut.s_axis_weight_tdata.value = 0
    dut.s_axis_act_tvalid.value = 0
    dut.s_axis_act_tlast.value = 0
    dut.s_axis_act_tdata.value = 0
    dut.m_axis_result_tready.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await RisingEdge(dut.clk)


async def load_weights(dut, w_raw):
    beats = weight_load_beats(w_raw)  # already in the required reverse-row order
    packed = [(pack_lanes(row), i == len(beats) - 1) for i, row in enumerate(beats)]
    await send_axi_stream(
        dut.clk, dut.s_axis_weight_tdata, dut.s_axis_weight_tvalid,
        dut.s_axis_weight_tready, dut.s_axis_weight_tlast, packed,
    )


async def run_matmul(dut, a_raw, w_raw):
    """Loads w_raw, streams a_raw's rows, returns the DUT's (M,N) result
    array (Q8.8 raw, int64) collected concurrently with the send."""
    await load_weights(dut, w_raw)

    m = a_raw.shape[0]
    collector = cocotb.start_soon(
        collect_axi_stream(dut.clk, dut.m_axis_result_tdata, dut.m_axis_result_tvalid,
                            dut.m_axis_result_tlast, m)
    )

    act_beats = [(pack_lanes(a_raw[i]), i == m - 1) for i in range(m)]
    await send_axi_stream(
        dut.clk, dut.s_axis_act_tdata, dut.s_axis_act_tvalid,
        dut.s_axis_act_tready, dut.s_axis_act_tlast, act_beats,
    )

    packed_beats, lasts = await collector
    assert lasts[-1] == 1, "last output beat should carry tlast"
    assert sum(lasts) == 1, "tlast should be set on exactly one output beat"

    rows = [unpack_lanes_signed(b, N) for b in packed_beats]
    return np.array(rows, dtype=np.int64)


@cocotb.test()
async def directed_identity_adjacent(dut):
    """W = identity except W[1][2]=0.5 -- one cross term, easy to check
    by hand: C[m][2] = 0.5*A[m][1] + A[m][2], every other column is a
    straight passthrough of A[m][j]."""
    await reset_dut(dut)

    w = np.eye(N, dtype=np.int64) * to_q88(1.0)
    w[1, 2] = to_q88(0.5)

    a = np.array([
        [to_q88(1), to_q88(2), to_q88(3), to_q88(4)],
        [to_q88(10), to_q88(20), to_q88(30), to_q88(40)],
    ])

    got = await run_matmul(dut, a, w)
    expected = systolic_matmul(a, w)

    assert np.array_equal(got, expected), (
        f"directed test mismatch:\ngot=\n{got}\nexpected=\n{expected}"
    )
    dut._log.info(f"directed_identity_adjacent: PASS, C=\n{got}")


@cocotb.test()
async def randomized_matmul(dut):
    """20 trials, each a fresh reset + random weight matrix + a random
    burst of 1-6 activation rows, values wide enough to occasionally
    hit saturation as well as the ordinary case."""
    await reset_dut(dut)
    rng = random.Random(1234)  # fixed seed: reproducible on failure

    trials = 20
    passed = 0
    for t in range(trials):
        if t > 0:
            await reset_dut(dut)

        w = np.array(
            [[rng.randint(-2000, 2000) for _ in range(N)] for _ in range(N)],
            dtype=np.int64,
        )
        rows = rng.randint(1, 6)
        a = np.array(
            [[rng.randint(-2000, 2000) for _ in range(N)] for _ in range(rows)],
            dtype=np.int64,
        )

        got = await run_matmul(dut, a, w)
        expected = systolic_matmul(a, w)

        if not np.array_equal(got, expected):
            mismatch = np.argwhere(got != expected)
            raise AssertionError(
                f"trial {t}: mismatch at {mismatch.tolist()}\n"
                f"got=\n{got}\nexpected=\n{expected}\nW=\n{w}\nA=\n{a}"
            )
        passed += 1

    dut._log.info(f"randomized_matmul: PASS ({passed}/{trials} trials, all bit-exact)")


@cocotb.test()
async def randomized_saturating(dut):
    """Same as randomized_matmul but with large-magnitude values so most
    outputs are expected to saturate -- specifically exercises the
    round+saturate path rather than relying on it coming up by chance."""
    await reset_dut(dut)
    rng = random.Random(5678)

    trials = 10
    for t in range(trials):
        if t > 0:
            await reset_dut(dut)

        w = np.array(
            [[rng.choice([-32000, -20000, 20000, 32000]) for _ in range(N)] for _ in range(N)],
            dtype=np.int64,
        )
        a = np.array(
            [[rng.choice([-32000, -20000, 20000, 32000]) for _ in range(N)] for _ in range(2)],
            dtype=np.int64,
        )

        got = await run_matmul(dut, a, w)
        expected = systolic_matmul(a, w)

        assert np.array_equal(got, expected), (
            f"saturating trial {t} mismatch:\ngot=\n{got}\nexpected=\n{expected}"
        )

    dut._log.info(f"randomized_saturating: PASS ({trials}/{trials} trials, all bit-exact)")
