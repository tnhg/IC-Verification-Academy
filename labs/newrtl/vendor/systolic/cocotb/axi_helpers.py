"""AXI4-Stream driving/collecting helpers shared by the cocotb tests.
Packing/unpacking lanes is kept here rather than duplicated per test,
for the same reason model.golden_model centralizes weight_load_beats():
hand-packing a multi-lane beat is exactly how this repo's own Verilog
testbench got weight beats backwards once already.
"""
from cocotb.triggers import RisingEdge


def pack_lanes(values, width=16):
    """values in natural lane order (lane 0 at the LSB)."""
    packed = 0
    for i, v in enumerate(values):
        packed |= (int(v) & ((1 << width) - 1)) << (i * width)
    return packed


def unpack_lane_signed(packed, idx, width=16):
    raw = (int(packed) >> (idx * width)) & ((1 << width) - 1)
    if raw & (1 << (width - 1)):
        raw -= 1 << width
    return raw


def unpack_lanes_signed(packed, count, width=16):
    return [unpack_lane_signed(packed, i, width) for i in range(count)]


async def send_axi_stream(clk, tdata_sig, tvalid_sig, tready_sig, tlast_sig, beats):
    """beats: list of (packed_data, is_last). Holds tvalid high across the
    whole burst (no gaps) and respects tready, retrying a beat if it
    wasn't accepted on the first attempted edge.

    Reads tready_sig right after RisingEdge with no ReadOnly() in
    between: tready here is driven by a single always-combinational
    assign with no other writer racing it, so the value is already
    settled by the time this coroutine resumes, and staying out of the
    ReadOnly phase means the very next line can write the next beat's
    data without cocotb rejecting the write.
    """
    tvalid_sig.value = 1
    for data, last in beats:
        tdata_sig.value = data
        tlast_sig.value = 1 if last else 0
        await RisingEdge(clk)
        while tready_sig.value != 1:
            await RisingEdge(clk)
    tvalid_sig.value = 0
    tlast_sig.value = 0


async def collect_axi_stream(clk, tdata_sig, tvalid_sig, tlast_sig, count):
    """Runs concurrently with the sender (via cocotb.start_soon) --
    output can start arriving before the input burst finishes, so this
    can't just run after the sender returns without missing beats."""
    packed_beats = []
    lasts = []
    while len(packed_beats) < count:
        await RisingEdge(clk)
        if tvalid_sig.value == 1:
            packed_beats.append(int(tdata_sig.value))
            lasts.append(int(tlast_sig.value))
    return packed_beats, lasts
