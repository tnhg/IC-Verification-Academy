"""Shared cocotb testbench utilities for the cordic-core regressions.

Sampling convention used by every coroutine: drive right after a rising
edge, sample in the ReadOnly phase of the same cycle (all values settled),
then NextTimeStep + RisingEdge. A beat is valid && ready observed in a
settled cycle.
"""

import random

from cocotb.clock import Clock
from cocotb.triggers import RisingEdge

import cocotb


async def start_clock_and_reset(dut, extra_inputs=()):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    for sig in extra_inputs:
        sig.value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)


async def random_backpressure(dut, tready, rng, p_ready=0.7):
    while True:
        await RisingEdge(dut.clk)
        tready.value = 1 if rng.random() < p_ready else 0



def make_rng(name, base_seed):
    return random.Random(f"{name}-{base_seed}")
