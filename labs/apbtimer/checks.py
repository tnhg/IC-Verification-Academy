"""Independent checks for the upstream VCD and the 31-edge lesson."""
import re

EDGES = "VCD edges=7382 AW=338 W=338 AR=332 B=337 R=332 APB=669 waits=1294 RAM_masks=16"
CASES = {
    "lanes": ("LANES PASS merged=11bb33dd count_write=SLVERR pending_masked=1 clear=1", 940000),
    "sweep": ("SWEEP PASS modes=2 reload=0..17 cases=36", 12080000),
    "snapshot": ("SNAPSHOT PASS sample=8 extra_stall=10 live_after=0 pending=1", 400000)
}
TIMELINE = ("TIMELINE PASS ticks=31 writes=5 expiry=17,22,27 simultaneous_clear=22 cleared=28\n"
            "timeline.sv:91: $finish called at 326000 (1ps)\n")
MISMATCH = ("FATAL: timeline.sv:85: COUNT_MISMATCH tick=14 expected=3 got=5\n"
            "       Time: 166000  Scope: timeline\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clean(text):
    require(not re.search(r"(?i)\b(?:failed|fail|error|warning|timeout|traceback|sorry|fatal|unable)\b", text),
            "Unexpected diagnostic")


def inspect_vcd(data):
    """Sample the previously settled values at each nominal rising edge.

    This reads only DUT wires, ignoring the upstream testbench's own counters.
    """
    ids, stack, state = {}, [], {}
    masks = [0] * 16
    edges = writes = reads = waits = 0
    counts = dict.fromkeys(("aw", "w", "ar", "b", "r"), 0)
    text = data.decode("ascii")
    require("$timescale\n\t1ps\n" in text and "#73820000" in text, "Bad waveform footer")
    for row in map(str.strip, text.splitlines()):
        if row.startswith("$scope"):
            stack.append(row.split()[2])
        elif row.startswith("$upscope"):
            stack.pop()
        elif row.startswith("$var") and stack == ["tb", "dut"]:
            _, _, _, code, name, *_ = row.split()
            ids[code] = name
        elif row.startswith("#") and int(row[1:]) % 10000 == 5000:
            edges += 1
            require(state["clk"] == "0", "Invalid clock phase")
            if state["resetn"] == "0":
                continue
            for sig in counts:
                if state[sig + "valid"] == state[sig + "ready"] == "1":
                    counts[sig] += 1
            if state["psel"] == state["penable"] == "1":
                if state["pready"] == "0":
                    waits += 1
                elif state["pwrite"] == "1":
                    writes += 1
                    if state["ram_sel"] == state["commit"] == "1":
                        masks[int(state["pstrb"], 2)] += 1
                else:
                    reads += 1
        elif row and row[0] in "01xzb":
            value, key = row[1:].split() if row.startswith("b") else (row[0], row[1:])
            if key in ids:
                state[ids[key]] = value
    require((writes, reads) == (337, 332), "APB read/write discrepancy")
    require(masks == [16 + (i == 5) + 65*(i == 15) for i in range(16)], f"Bad RAM masks {masks}")
    msg = (f"VCD edges={edges} " + " ".join(f"{k.upper()}={v}" for k,v in counts.items())
           + f" APB={writes+reads} waits={waits} RAM_masks={len(masks)}")
    require(msg == EDGES, msg)
    return msg


def check_trace(text, fault):
    """Compare the ordered trace with a queue of software writes and absolute deadlines."""
    offers = {1:(0,8,15),6:(8,7,1),11:(0,5,15),19:(12,1,1),25:(12,1,1)}
    expected = []
    reload = count = run = pending = 0
    for t in range(15 if fault else 31):
        ax = int(t in offers)
        resp = int(t-4 in offers)
        setup = int(t-2 in offers)
        commit = int(t-3 in offers)
        sel = setup or commit
        a, d, s = offers.get(t,(0,0,0))
        p, v, m = offers.get(t-3, offers.get(t-2,(0,0,0)))
        before = (reload, count, run, pending)
        if commit:
            if p == 0:
                reload = v
            elif p == 8:
                run = 1
            elif p == 12:
                pending = 0
        if run:
            count = (17-t) if t < 17 else 5-(t-17)%5
            if t in (17,22,27):
                pending = 1
        if fault and t == 14:
            count = 5
        expected.append(
            f"TRACE tick={t} resetn={int(t!=0)} aw={ax} w={ax} b={resp} "
            f"axaddr={a+ax*0x40001000:08x} axdata={d:08x} axstrb={s:x} "
            f"sel={sel} en={commit} ready=1 wr={sel} addr={p+sel*0x40001000:08x} data={v:08x} "
            f"strb={m:x} commit={commit} reload={before[0]}->{reload} count={before[1]}->{count} "
            f"run={before[2]}->{run} pending={before[3]}->{pending} irq={before[3]}->{pending}")
    require(text == "\n".join(expected) + "\n" + (MISMATCH if fault else TIMELINE), "Incorrect timeline")

