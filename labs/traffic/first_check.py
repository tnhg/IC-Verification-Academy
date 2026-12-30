"""Exercise all eight checker masks on one production RTL and three temporary teaching variants."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import run

ROOT = run.ROOT
TB = "first_check.sv"
LOG = "logs/first_check.log"
RESULTS = {"original": "100/100", "early": "100/001", "late": "010/100", "both": "001/001"}
TARGET = b"ALL_RED_TO_EW: begin\n                ns_light = RED;\n                ew_light = RED;"


def variant(name):
    files = run.sources(name == "early")
    if name in ("late", "both"):
        replacement = (TARGET.replace(b"ns_light = RED", b"ns_light = YELLOW")
                       if name == "late" else TARGET.replace(b" = RED", b" = GREEN"))
        run.require(files[run.RTL].count(TARGET) == 1, "Missing output case")
        files[run.RTL] = files[run.RTL].replace(TARGET, replacement)
    files[TB] = (ROOT / TB).read_bytes()
    return files


def header(name, files):
    return f"CASE {name} RTL_SHA256 {run.digest(files[run.RTL])}"


def expected(name, pins):
    yield header(name, variant(name))
    for step, pair in enumerate(["001/100"] * 4 + ["010/100"] * 2 + [pins], 1):
        yield f"LIGHT step={step} ns={21 if step == 1 else 10 * step + 7} got={pair}"
    ns, ew = pins.split("/")
    for mask in range(8):
        trip = any((mask & 1 and ns == ew == "001", mask & 2 and ns != "100", mask & 4 and ew != "100"))
        yield f"CHECK rules={mask:03b} alarm={int(trip)}"
    stop = next(n for n, line in enumerate((ROOT / TB).read_text().splitlines(), 1) if "$finish;" in line)
    yield f"{TB}:{stop}: $finish called at 77000 (1ps)"


def intro():
    return [run.META["commit"], *run.VERSIONS, "TB_SHA256 " + run.digest((ROOT / TB).read_bytes())]


def verify(text):
    lines = intro()
    for name, pins in RESULTS.items():
        lines.extend(expected(name, pins))
    run.require(text.splitlines() == lines, "Wrong checker archive or source hash")


def execute():
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "first_check.py"], cwd=ROOT)
    rows = intro()
    for name in RESULTS:
        files = variant(name)
        with tempfile.TemporaryDirectory() as tmp:
            env = run.prepare(Path(tmp), files)
            rows.append(header(name, files))
            for cmd in (["iverilog", "-g2012", "-s", "first_check", "-o", "test.vvp", run.RTL, TB],
                        ["vvp", "test.vvp"]):
                p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp, env=env,
                                   text=True, timeout=20)
                run.require(p.returncode == 0, f"{cmd[0]} failed\n{p.stdout}")
                rows.extend(p.stdout.splitlines())
    raw = "\n".join(rows) + "\n"
    print(raw, end="")
    verify(raw)
    (ROOT / ".runs").mkdir(exist_ok=True)
    (ROOT / ".runs/first_check.log").write_text(raw, encoding="utf8")
    print("PASS first_check | 4 independent RTL runs, 28 pin samples, 32 alarm results")
    return 0


if __name__ == "__main__":
    sys.exit(execute())
