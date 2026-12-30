"""Run all upstream CORDIC CI seeds and directed pipeline checks, or one negative control."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
SOURCE = json.loads((ROOT / "source.json").read_text())
IV = ROOT / ".runtime/usr"
IVL = IV / "lib/x86_64-linux-gnu/ivl"
VENV = ROOT.parent / "rtl/.venv"
SEEDS = (0, 7, 42)
UPSTREAM = ("mixed_ops_bit_exact", "sincos_accuracy_sweep", "vectoring_accuracy")
DIRECTED = ("fold_and_stall", "reset_while_full")
EXPECTED_FAULT = "POSITION_MISMATCH id=0 got=(-16387, 0, -1) expected=(-16388, 0, -1)"


def verified_sources():
    for rel, digest in SOURCE["files"].items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Invalid source file entry")
        data = (ROOT / "vendor/cordic" / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Source changed: {rel}")
        yield rel, data


def substitute(path, before, after, log):
    text = path.read_text()
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected source in {path.name}")
    path.write_text(text.replace(before, after))
    print(f"Scratch copy only: {path.name}: {before!r} => {after!r}", file=log)


def command(work, env, log, argv):
    args = list(map(str, argv))
    print("\n$ " + " ".join(args), file=log, flush=True)
    proc = subprocess.run(args, cwd=work, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, timeout=45)
    output = proc.stdout
    log.write(output)
    log.flush()
    if proc.returncode or re.search(r"(?im)^\s*(?:error\b|fatal\b|warning\b)|:\s*(?:warning|error):", output):
        raise RuntimeError(f"{Path(args[0]).name} failure ({proc.returncode})")
    return output


def simulate(work, env, log, module, seed, fault=False):
    names = UPSTREAM if module == "test_cordic" else DIRECTED
    if fault:
        names = names[:1]
    header = f"MODULE={module} TB_SEED={seed}"
    xml = work / f"{module}-{seed}.xml"
    run_env = dict(env, MODULE=module, TB_SEED=str(seed), RANDOM_SEED=str(seed),
                   COCOTB_RESULTS_FILE=str(xml))
    if fault:
        run_env["TESTCASE"] = names[0]
    print("\n" + header, file=log)
    output = command(work, run_env, log, [
        IV / "bin/vvp", "-M", IVL, "-M", VENV / "lib/python3.8/site-packages/cocotb/libs",
        "-m", "libcocotbvpi_icarus", "cordic.vvp"])
    cases = list(ET.parse(xml).iter("testcase"))
    if tuple(c.get("name") for c in cases) != names or any(
        c.get("classname") != module or float(c.get("sim_time_ns", "0")) <= 0 for c in cases
    ):
        raise RuntimeError(f"Incomplete XML test coverage: {header}")
    statuses = [child.tag for c in cases for child in c if child.tag in ("failure", "error", "skipped")]
    if fault:
        if statuses != ["failure"] or "TESTS=1 PASS=0 FAIL=1 SKIP=0" not in output or EXPECTED_FAULT not in output:
            raise RuntimeError("Did not detect the intended one-bit discrepancy")
        return "DETECTED cordic | " + EXPECTED_FAULT
    n = len(names)
    if statuses or f"TESTS={n} PASS={n} FAIL=0 SKIP=0" not in output:
        raise RuntimeError(f"Test failure: {header}")
    if re.search(r"(?m)\b(?:WARNING|ERROR|CRITICAL|Traceback)\b", output):
        raise RuntimeError(f"Unexpected diagnostic: {header}")
    if module == "lab_checks":
        if "BOUNDARY PASS accepted=20 received=20 stalled=8" not in output or \
                "FLUSH PASS discarded=15 new=1 latency=15" not in output:
            raise RuntimeError("Missing pipeline check")
        for line in output.splitlines():
            if any(mark in line for mark in ("BOUNDARY PASS", "FLUSH PASS", "TRACE tick=")):
                print(line.split("cocotb.cordic")[-1].strip())
    print(f"PASS {header}: {', '.join(names)}")
    return n


def run(work, log, fault):
    print(f"{SOURCE['repo']} @ {SOURCE['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    for rel, data in verified_sources():
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    shutil.copyfile(ROOT / "lab_checks.py", work / "tb/lab_checks.py")
    if not (IV / "bin/iverilog").is_file() or not (VENV / "bin/python3").is_file():
        raise RuntimeError("Install the local runtime first: see labs/bonus/README.md")
    # Upstream uses the cocotb 2.0 runner. Drive VPI directly in 1.9.2 and
    # change the Clock keyword in the temporary helper, preserving 10 ns.
    substitute(work / "tb/tblib.py", '10, unit="ns"', '10, units="ns"', log)
    if fault:
        substitute(work / "rtl/cordic.sv", "assign x_out   = xp[ITER];",
                   "assign x_out   = xp[ITER] ^ 18'd1;", log)
    env = dict(PATH=f"{VENV}/bin:/usr/bin:/bin", HOME=str(work), TMPDIR=str(work),
               LANG="C.UTF-8", PYTHONPATH=f"{work}/tb:{work}/model",
               VIRTUAL_ENV=str(VENV), PYTHONNOUSERSITE="1", PYTHONHASHSEED="0",
               TOPLEVEL="cordic", TOPLEVEL_LANG="verilog", COCOTB_ANSI_OUTPUT="0",
               LIBPYTHON_LOC="/usr/lib/x86_64-linux-gnu/libpython3.8.so.1.0")
    command(work, env, log, [IV / "bin/iverilog", "-B", IVL, "-g2012", "-s", "cordic",
                             "-o", "cordic.vvp", "rtl/cordic.sv"])
    if fault:
        return simulate(work, env, log, "lab_checks", 0, True)
    passed = sum(simulate(work, env, log, "test_cordic", seed) for seed in SEEDS)
    passed += simulate(work, env, log, "lab_checks", 0)
    return f"PASS cordic | {passed} tests | 0 failed | 0 skipped"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["cordic"])
    parser.add_argument("--fault", action="store_true")
    args = parser.parse_args()
    if os.name == "nt":
        cmd = ["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3", "run.py", "cordic"]
        return subprocess.call(cmd + (["--fault"] if args.fault else []), cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    path = runs / ("cordic.fault.log" if args.fault else "cordic.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="sim-") as sub:
        scratch = Path(sub) / "run.log"
        with scratch.open("w") as log:
            try:
                status = run(Path(sub), log, args.fault)
            except Exception as exc:
                status = f"FAIL cordic | {exc}"
            print(status, file=log)
        scratch.replace(path)
    if status.startswith("FAIL"):
        print(path.read_text()[-1700:], file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
