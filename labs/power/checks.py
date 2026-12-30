"""Portable provenance checks, public-interface reference model and regression expectations."""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "vendor/power"
META = json.loads((ROOT / "source.json").read_text("utf-8"))
META_DIGEST = "d4e5a70ba766dd7bbebd68a10465a5101977b3b6db597eedc830740d209508d9"
IV = "Icarus Verilog version 12.0 (stable) ()"
VVP = "Icarus Verilog runtime version 12.0 (stable) ()"
YOSYS = "Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)"
VERILATOR = "Verilator 5.020 2024-01-01 rev (Debian 5.020-1)"
UPSTREAM = ("mkdir -p build\n"
            "iverilog -g2012 -Wall -s tb_power_island_fsm -o build/sim rtl/power_island_fsm.sv tb/tb_power_island_fsm.sv\n"
            "vvp build/sim\n"
            "PASS: power/clock/reset sequencing, shutdown, timeout, fault interlock and clear\n"
            "tb/tb_power_island_fsm.sv:67: $finish called at 280 (1s)\n")
SYNTH = ("mkdir -p build\nyosys -Q -T -l build/synthesis.log -p 'read_verilog -sv rtl/power_island_fsm.sv; "
         "hierarchy -check -top power_island_fsm; synth -top power_island_fsm; stat'\n")
BUILD = "iverilog -g2012 -Wall -s {0} -o {0}.vvp rtl/power_island_fsm.sv {0}.sv"
SVA = "verilator -Wall --binary --timing --assert -j 4 --top-module timeline power_island_fsm.sv timeline.sv"
PLAY = "./obj_dir/Vtimeline"
MUTATION = "Scratch only: refuse power_good on the final permitted edge"
FAILURE = "ACK_LOST tick=5 expected=2 got=6"
DETECTED = "DETECTED power | " + FAILURE
SUMMARY = "PASS power | upstream complete | 4 independent probes | synthesis 651 cells"
OUT = ["00010", "10010", "11010", "11110", "11101", "00010", "00010"]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sources():
    require(sha256((ROOT / "source.json").read_bytes()).hexdigest() == META_DIGEST, "Source metadata")
    names = {p.relative_to(VENDOR).as_posix() for p in VENDOR.rglob("*") if p.is_file()}
    require(names == set(META["files"]) and len(names) == 11, "Unexpected source inventory")
    for rel, digest in META["files"].items():
        path = VENDOR / rel
        require(not path.is_symlink() and VENDOR.resolve() in path.resolve().parents, "Bad input path")
        data = path.read_bytes()
        require(sha256(data).hexdigest() == digest, "Changed original: " + rel)
        yield rel, data


def clean(text):
    require(not re.search(r"(?im)(?:^|\s)(?:%?(?:warning|error|fatal)\b|fail(?:ed|ure)?\b|traceback\b|"
                          r"segmentation fault|unable to|make(?:\[\d+\])?: \*\*\*)", text), "Tool diagnostic")


def check_synth(report):
    clean(report)
    require(report.startswith(SYNTH) and report.count("Found and reported 0 problems.") == 2, "Synthesis checks")
    require(re.findall(r"Number of cells:\s*(\d+)", report) == ["651", "651"], "Cell count mismatch")
    tail = report.split("3.26. Executing CHECK pass")[-1]
    require("Checking module power_island_fsm..." in tail and "4. Printing statistics." in tail,
            "Missing synthesis statistics")
    parts = dict(re.findall(r"(?m)^\s+(\$_\w+_)\s+(\d+)$", tail))
    require(len(parts) == 11 and sum(map(int, parts.values())) == 651 and
            parts.get("$_DFFE_PN0P_") == "52", "Cell distribution mismatch")
    digest = sha256(report[len(SYNTH):].encode()).hexdigest()
    return f"SYNTH PASS cells=651 problems=0 report_sha256={digest}"


def windows():
    total = 0
    for i, cfg in enumerate((0, 1, 2, 3, 4, 255, 256, 32768, 65535), 1):
        # Reset + start, then all preceding phases consume the full deadline.
        n = max(2, cfg)
        total += sum(2 + p*n + offset for p in (1, 2, 3) for offset in (-1, 0, 1))
        yield f"WINDOW cfg={cfg} trials={i*9} advances={i*6} expired={i*3} edges={total}\n"
    yield f"DEADLINE PASS trials=81 advances=54 expired=27 edges={total}\n"
    yield f"deadline.sv:83: $finish called at {total*10+6} (1s)\n"


PROBES = {
    "deadline": "".join(windows()),
    "interlock": ("PULSE masked=1 sampled=0 events=0\nPULSE masked=1 sampled=2 events=1\n"
                  "INTERLOCK PASS short=1 held=1 async_reset=1 events=0\n"
                  "interlock.sv:73: $finish called at 136 (1s)\n"),
    "matrix": "MATRIX CAPTURE rows=1280\nmatrix.sv:69: $finish called at 61446 (1s)\n",
}


def predict(old, terminal, bits):
    on, off, pg, ck, rd, fault, clear = map(int, bits)
    if fault:
        return 6
    if old == 6:
        return 0 if clear else 6
    if old == 0:
        return on
    if off:
        return 5
    if old in (1, 2, 3):
        if (pg, ck, rd)[old-1]:
            return old+1
        return 6 if terminal else old
    return 0 if old == 5 else 4


def check_matrix(data):
    rows = data.decode("ascii").splitlines()
    require(len(rows) == 1280, "Incomplete matrix")
    i = 0
    pairs = set()
    for terminal, stages in [(0, range(7)), (1, (1, 2, 3))]:
        for old in stages:
            for mask in range(128):
                bits = f"{mask:07b}"
                new = predict(old, terminal, bits)
                pairs.add((old, new))
                a, b = int(old == 6), int(new == 6)
                before = OUT[0] if bits[5] == "1" else OUT[old]
                expected = (f"{old} {terminal} {bits} {before} {a} {a} "
                            f"{new} {OUT[new]} {b} {int(a or b)}")
                require(rows[i] == expected, f"Transition {i+1} expected {expected} got {rows[i]}")
                i += 1
    return f"MATRIX PASS rows={i} pairs={len(pairs)} sha256={sha256(data).hexdigest()}"


def observe(state, fault, events):
    pe, ce, rel, iso, ready = OUT[0 if fault else state]
    return (f"state={state} pe={pe} ce={ce} rel={rel} iso={iso} ready={ready} "
            f"latched={int(state==6)} events={events}\n")


def check_trace(text, fault):
    # Explicit pin schedule. The absolute edge deadline is recomputed at phase entry.
    masks = [0, 64, 0, 0, 16, 16, 16, 24, 24, 24, 28, 28, 63, 3, 1,
             64, 0, 0, 0, 1, 64, 16, 24, 28, 60, 0, 0]
    deadline = state = events = 0
    rows = text.splitlines(keepends=True)
    require(len(rows) == (14 if fault else 56), "Missing or extra observations")
    for tick, bits in enumerate(masks):
        mask = f"{bits:07b}"
        on, off, pg, ck, rd, bad, clear = map(int, mask)
        cfg = 3 if tick < 20 else 1
        expected = (f"TRACE tick={tick} rst_n={int(tick!=0)} limit={cfg} on={on} off={off} "
                    f"pg={pg} ck={ck} rd={rd} fault={bad} clear={clear} " + observe(state, bad, events))
        require(rows[tick*2] == expected, f"Before tick={tick}")
        if fault and tick == 5:
            break
        new = predict(state, tick == deadline, mask)
        if fault and tick == 4:
            require(new == 2, "Fault point no longer distinguishes the deadline")
            new = 6
        if new != state and new in (1, 2, 3):
            deadline = tick + max(2, cfg)
        events += int(new == 6 and state != 6)
        state = new
        require(rows[tick*2+1] == f"AFTER tick={tick} " + observe(state, bad, events),
                f"After tick={tick}")
    if fault:
        ending = ("[65] %Fatal: timeline.sv:24: Assertion failed in TOP.timeline.pg_progress: " +
                  FAILURE + "\n%Error: timeline.sv:24: Verilog $stop\nAborting...\n")
        require("".join(rows[-3:]) == ending, "Expected SVA failure missing")
    else:
        ending = ("TIMELINE PASS ticks=27 pg=2 ck=2 rd=2 mask=2 fault=1 clear=2 events=2\n"
                  "- timeline.sv:91: Verilog $finish\n")
        require("".join(rows[-2:]) == ending, "Incomplete SVA timeline")
