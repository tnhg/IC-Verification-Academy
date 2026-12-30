"""Strict, deterministic checks for the local RLE regression and the offline audit."""
from hashlib import sha256
import json
from pathlib import Path
import re

from cases import require

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "vendor/rle"
META = json.loads((ROOT / "source.json").read_text("utf-8"))
META_DIGEST = "cdbd4ba0ae49b291a0b690f9faabc1bf7abb0ed47210a2a4aec0436be8273ae1"
IV = "Icarus Verilog version 12.0 (stable) ()"
VVP = "Icarus Verilog runtime version 12.0 (stable) ()"
YOSYS = "Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)"
UPSTREAM = ("mkdir -p build\n"
            "iverilog -g2012 -Wall -s tb_trace_rle32 -o build/sim rtl/trace_rle32.sv tb/tb_trace_rle32.sv\n"
            "vvp build/sim\n"
            "PASS: lossless RLE runs, packet marker, input stall and output backpressure\n"
            "tb/tb_trace_rle32.sv:53: $finish called at 220 (1s)\n")
SYNTH = ("mkdir -p build\nyosys -Q -T -l build/synthesis.log -p 'read_verilog -sv rtl/trace_rle32.sv; "
         "hierarchy -check -top trace_rle32; synth -top trace_rle32; stat'\n")
RESET = ("RESET PASS partial=1 change=1 stalled_last=1 new_samples=1 new_runs=1\n"
         "reset_probe.sv:69: $finish called at 126 (1s)\n")
REPLAY = {
    "limits": ("REPLAY PASS ticks=35783 samples=35195 runs=269 frames=261 blocked=586 held=310 terminal_held=302\n"
               "replay.sv:79: $finish called at 357846 (1s)\n"),
    "mixed": ("REPLAY PASS ticks=67734 samples=39703 runs=4705 frames=1140 blocked=13137 held=5125 terminal_held=1178\n"
              "replay.sv:79: $finish called at 677356 (1s)\n")
}
BUILD = "iverilog -g2012 -Wall -s {0} -o {0}.vvp rtl/trace_rle32.sv {0}.sv"
PLAY = "vvp -N timeline.vvp"
MUTATION = "Scratch only: copy s_last before accepting the 256th equal sample"
FAILURE = "EARLY_LAST tick=257 accepted=255 run=0 expected=0 got=1"
DETECTED = "DETECTED rle | " + FAILURE
SUMMARY = "PASS rle | upstream complete | 4 independent probes | synthesis 398 cells"


def sources():
    require(sha256((ROOT / "source.json").read_bytes()).hexdigest() == META_DIGEST, "Changed manifest")
    names = {p.relative_to(VENDOR).as_posix() for p in VENDOR.rglob("*") if p.is_file()}
    require(names == set(META["files"]) and len(names) == 11, "Unexpected source inventory")
    for rel, digest in META["files"].items():
        path = VENDOR / rel
        require(not path.is_symlink() and VENDOR.resolve() in path.resolve().parents, "Bad input path")
        data = path.read_bytes()
        require(sha256(data).hexdigest() == digest, "Changed original: " + rel)
        yield rel, data


def clean(text):
    require(not re.search(r"(?im)(?:^|\s)(?:warning\b|error\b|fatal\b|fail(?:ed|ure)?\b|traceback\b|"
                          r"segmentation fault|unable to|make(?:\[\d+\])?: \*\*\*)", text), "Tool diagnostic")


def check_synth(report):
    clean(report)
    require(report.startswith(SYNTH) and report.count("Found and reported 0 problems.") == 2,
            "Missing synthesis checks")
    require(re.findall(r"Number of cells:\s*(\d+)", report) == ["398", "398"], "Cell count mismatch")
    tail = report.split("3.26. Executing CHECK pass")[-1]
    require("Checking module trace_rle32..." in tail and "4. Printing statistics." in tail,
            "Final report missing")
    parts = dict(re.findall(r"(?m)^\s+(\$_\w+_)\s+(\d+)$", tail))
    require(len(parts) == 11 and sum(map(int, parts.values())) == 398 and
            parts.get("$_DFFE_PN0P_") == "106", "Cell distribution mismatch")
    digest = sha256(report[len(SYNTH):].encode()).hexdigest()
    return f"SYNTH PASS cells=398 problems=0 report_sha256={digest}"


def check_trace(text, fault):
    # Closed-form expectations for this one schedule. No DUT state is read.
    rows = text.splitlines(keepends=True)
    steps = 258 if fault else 265
    require(len(rows) == steps+2, "Extra or missing timeline rows")
    for t in range(steps):
        samples = min(max(0, t-1), 255) + int(t >= 261) + int(t >= 263)
        runs = int(t >= 260) + int(t >= 262) + int(t >= 264)
        sv, sr = int(1 <= t <= 262), int(t <= 255 or t in (260, 262, 264))
        sd, sl = "a5a55a5a" if sv else "00000000", int(256 <= t <= 262)
        mv, mr = int(t in (257, 258, 259, 261, 263)), int(t not in (257, 258))
        md = "a5a55a5a" if t >= 2 else "00000000"
        mc = samples if t < 260 else int(t in (261, 263))
        ml = int(t in (261, 263) or (fault and t == 257))
        expected = (f"TRACE tick={t} rst_n={int(t>0)} sv={sv} sr={sr} sd={sd} sl={sl} "
                    f"mv={mv} mr={mr} md={md} mc={mc} ml={ml} take={sv&sr} send={mv&mr} "
                    f"samples={samples} runs={runs}\n")
        require(rows[t] == expected, f"Unexpected time sample tick={t}")
    if fault:
        ending = f"FATAL: timeline.sv:43: {FAILURE}\n       Time: 2581  Scope: timeline\n"
    else:
        ending = "TIMELINE PASS ticks=265 samples=257 runs=3 frames=2\ntimeline.sv:64: $finish called at 2656 (1s)\n"
    require("".join(rows[steps:]) == ending, "Incorrect simulation ending")
