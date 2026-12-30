"""Compile and run pinned RTL projects in a fresh workspace. No elevated privileges."""
import argparse
import ast
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
SEED = 20261229


def copy_verified(name, target):
    source = ROOT / "vendor" / name
    for rel, expected in SOURCES[name]["files"].items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Invalid source entry")
        content = (source / rel).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise RuntimeError(f"Changed source: {rel}. Restore the original file for a scored run.")
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)


def run_checked(cmd, cwd, env, log, timeout=180):
    print("\n$ " + " ".join(cmd), file=log, flush=True)
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, start_new_session=True)
    try:
        output = proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        output = proc.communicate()[0]
        log.write(output.decode(errors="replace"))
        raise RuntimeError(f"Timeout after {timeout}s")
    result = output.decode(errors="replace")
    log.write(result)
    log.flush()
    diagnostics = r"(?im)^[ \t]*(?:error\b|fatal:|traceback|.*:\s+(?:error|warning):|.*Warning:)"
    if proc.returncode or re.search(diagnostics, result):
        raise RuntimeError(f"Unexpected exit or diagnostic ({proc.returncode}): {cmd}")
    return result


def size_disabled_inputs(work, log):
    # Icarus warns about width pruning on unsized zeroes in unused FIFO ports.
    # Only change the literal sizes for these four disabled sideband signals.
    for wrapper in ("axil", "wbs_8", "wbs_16"):
        path = work / "rtl" / f"i2c_master_{wrapper}.v"
        text = path.read_text()
        for port, width, count in (("keep", 1, 3), ("id", 8, 3), ("dest", 8, 3), ("user", 1, 1)):
            old, new = f".s_axis_t{port}(0)", f".s_axis_t{port}({width}'b0)"
            if text.count(old) != count:
                raise RuntimeError("Unexpected I2C wrapper")
            text = text.replace(old, new)
            print(f"Build-only width annotation: {path.name} {old} -> {new} x {count}", file=log)
        path.write_text(text)


def strengthen_wishbone_mux(tb, log):
    """Give the two address ranges distinguishable contents in a scratch copy."""
    script = tb / "test_wb_mux_2.py"
    body = script.read_text()
    start = '        print("test 3: write to slave 1")'
    old, new = r"b'\x11\x22\x33\x44'", r"b'\xa5\x5a\xc3\x3c'"
    if body.count(start) != 1:
        raise RuntimeError("Unexpected Wishbone mux test")
    first, second = body.split(start)
    if first.count(old) != 3 or second.count(old) != 3:
        raise RuntimeError("Unexpected Wishbone mux patterns")
    verify0 = f"assert wb_ram0_inst.read_mem(4,4) == {old}"
    verify1 = f"assert wb_ram1_inst.read_mem(4,4) == {new}"
    second = second.replace(old, new)
    if first.count(verify0) != 1 or second.count(verify1) != 1:
        raise RuntimeError("Unexpected Wishbone memory checks")
    first = first.replace(verify0, verify0 + "\n        assert wb_ram1_inst.read_mem(4,4) == bytes(4)")
    second = second.replace(verify1, verify1 + "\n        " + verify0)
    script.write_text(first + start + second)
    print("Scratch test: distinct RAM0=11223344 RAM1=a55ac33c; check both RAMs after each write", file=log)


def myhdl(name, work, env, log):
    tb = work / "tb"
    shutil.copyfile(ROOT / "myhdl_entry.py", tb / "myhdl_entry.py")
    if name == "wishbone":
        strengthen_wishbone_mux(tb, log)
    scripts = sorted(tb.glob("test_*.py"))
    if len(scripts) != {"uart": 2, "wishbone": 19, "i2c": 9, "lfsr": 15}[name]:
        raise RuntimeError("Incomplete MyHDL suite")
    for script in scripts:
        out = run_checked(["python3", "myhdl_entry.py", script.stem], tb, env, log)
        markers = re.findall(r"(?m)^test \d+:[^\n]*", out)
        declared = re.findall(r"""(?m)^\s*print\(["'](test \d+:[^\n]*?)["']\)""", script.read_text())
        if not markers or markers != declared:
            raise RuntimeError(f"Missing scenario markers in {script.name}")
        if "Cosimulation(" in script.read_text():
            if out.count("VVP clean exit 0") != 1:
                raise RuntimeError(f"Unconfirmed simulator exit for {script.name}")
            trace = script.with_suffix(".lxt")
            compiled = script.with_suffix(".vvp")
            if not trace.stat().st_size or not compiled.stat().st_size:
                raise RuntimeError(f"Missing simulation artifact for {script.name}")
            saved = ROOT / ".runs" / "waves" / name / trace.name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(trace, saved)
            print(f"Captured {trace.name} ({trace.stat().st_size} bytes)", file=log)
        print(f"PASS {script.name} ({len(markers)} scenarios)", file=log, flush=True)
        print(f"PASS {script.name}", flush=True)
    return len(scripts)


def verify_uart(data, log):
    # The upstream cocotb harness checks queue drainage. Also compare every
    # observed payload with a separately computed reference, including PRBS31.
    pattern = re.compile(r"Read data: bytearray\((b.+)\)\s*$", re.MULTILINE)
    received = [ast.literal_eval(x) for x in pattern.findall(data)]
    state, sequence = 0x7fffffff, bytearray()
    for _ in range(128):
        for _ in range(8):
            new_bit = ((state >> 30) ^ (state >> 27)) & 1
            state = ((state << 1) | new_bit) & 0x7fffffff
        sequence.append(state & 255)
    sizes = list(range(1, 16)) + [128]
    expected = [s[:n] for s in [bytes(range(128)), bytes(sequence)] for n in sizes] * 2
    if len(received) != len(expected):
        raise RuntimeError(f"UART missing log ({len(received)} of {len(expected)})")
    for i, (got, want) in enumerate(zip(received, expected), 1):
        if got != want:
            raise RuntimeError(f"UART payload mismatch #{i}: got {got.hex()}, expected {want.hex()}")
    print(f"PASS UART scoreboard: {len(received)} payloads / {sum(map(len, received))} bytes", file=log)


def cocotb(name, work, env, log):
    out = run_checked(["python3", "-m", "pytest", "-s", "--verbose", "--log-cli-level=INFO",
                       "--junitxml=pytest.xml", "--color=no"], work, env, log, 900)
    cases = list(ET.parse(work / "pytest.xml").iter("testcase"))
    sims = [case for f in work.glob("tb/*/sim_build/*/*results.xml")
            for case in ET.parse(f).iter("testcase")]
    if not cases or len(cases) != len(re.findall(r"\bTESTS=\d+ PASS=\d+ FAIL=0 SKIP=0\b", out)):
        raise RuntimeError("Incomplete cocotb summaries")
    if (len(cases), len(sims)) != {"uart": (2, 4), "lfsr": (48, 48)}[name]:
        raise RuntimeError("Unexpected simulation count")
    if any(node.tag in {"skipped", "failure", "error"} for c in cases + sims for node in c):
        raise RuntimeError("Failed/skipped or missing cocotb tests")
    if name == "uart":
        verify_uart(out, log)
    msg = f"PASS cocotb: {len(cases)} configurations / {len(sims)} simulations"
    print(msg, file=log)
    print(msg)
    return len(sims)


def environment(work):
    return dict(PATH=f"{ROOT}/bin:{ROOT}/.venv/bin:/usr/bin:/bin", LANG="C.UTF-8",
                PYTHONNOUSERSITE="1", RANDOM_SEED=str(SEED), PYTHONHASHSEED="0",
                SIM="icarus", COCOTB_ANSI_OUTPUT="0", COCOTB_REDUCED_LOG_FMT="1",
                HOME=str(work), TMPDIR=str(work))


def check(name):
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    logfile = runs / (name + ".log")
    with tempfile.TemporaryDirectory(dir=runs, prefix=f"{name}-") as build, logfile.open("w") as log:
        work = Path(build)
        env = environment(work)
        src = SOURCES[name]
        print(f"{src['repo']} @ {src['commit']}\n{datetime.datetime.now(datetime.timezone.utc).isoformat()}"
              f"\nWSL Ubuntu 20.04 / seed={SEED}\n", file=log)
        try:
            copy_verified(name, work)
            run_checked(["iverilog", "-V"], work, env, log)
            run_checked(["python3", "-c", "import sys,myhdl; print(sys.version); print('MyHDL', myhdl.__version__)"],
                        work, env, log)
            if name == "i2c":
                size_disabled_inputs(work, log)
            count = myhdl(name, work, env, log)
            if name in ("uart", "lfsr"):
                count += cocotb(name, work, env, log)
        except Exception as exc:
            print("FAIL", exc, file=log)
            print(f"FAIL {name}: {exc}. Full log: {logfile}", file=sys.stderr)
            return 1
        print(f"\nPASS {name} | {count} tests | 0 failed | 0 skipped", file=log)
        print(f"PASS {name} | {count} tests | {logfile}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=sorted(SOURCES))
    project = parser.parse_args().name
    if os.name == "nt":
        sys.exit(subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e",
                                  "/usr/bin/python3", "run.py", project], cwd=ROOT))
    sys.exit(check(project))
