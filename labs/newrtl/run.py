"""Run all upstream matrix tests and two independent checks, or detect a stall defect."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
SOURCE = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
PYTHON = ROOT / ".runtime/python"
IV = ROOT / ".runtime/icarus"
IVL = IV / "lib/ivl"
BENCHES = (("pe", 9), ("pe_array", 11), ("systolic_array", 34))
CASES = ("directed_identity_adjacent", "randomized_matmul", "randomized_saturating")
RTL = [f"rtl/{name}.v" for name, _ in BENCHES]
FREEZE = "FREEZE PASS accepted=12 received=12 stalled=7 last_stalled=2"
TIES = "TIES PASS rows=3 lanes=12 negative_half=-1 positive_half=1"
MISMATCH = "SPEC_MISMATCH wide=-128,-384 expected=-1,-2 observed=0,-1"
OBSERVED = "OBSERVED systolic | 6 upstream tests passed | 2 out-of-spec negative ties"
FAULT = "STALL_CHANGED tick=8 expected=0301020101010001 got=0302020201020002"
SUMMARY = "PASS systolic | 8 tests | 0 failed | 0 skipped"


def verified_sources():
    for rel, sha in SOURCE["files"].items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Unsafe source path")
        data = (ROOT / "vendor/systolic" / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("Changed source file: " + rel)
        yield rel, data


def edit_copy(path, before, after, log):
    data = path.read_text()
    if data.count(before) != 1:
        raise ValueError(f"Expected a single occurrence of {before!r} in {path.name}")
    path.write_text(data.replace(before, after))
    print(f"Scratch copy only: {path.name} {before!r} => {after!r}", file=log)


def command(work, env, log, argv, *, negative=False):
    args = list(map(str, argv))
    print("\n$ " + " ".join(args), file=log, flush=True)
    proc = subprocess.run(args, cwd=work, env=env, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=45)
    text = proc.stdout
    log.write(text)
    log.flush()
    if re.search(r"(?i)\b(?:warning|error|critical|traceback|failed|fail)\b(?![= ]0)", text):
        raise RuntimeError(f"Unexpected diagnostic from {args[0]}")
    if negative:
        pattern = r"FATAL: stream_checks\.sv:\d+: " + re.escape(FAULT)
        if proc.returncode != 1 or text.count("FATAL:") != 1 or not re.search(pattern, text):
            raise RuntimeError("Expected the first blocked row to change at tick 8")
        if "TRACE tick=7 out=0 ready=0 last=0 data=0301020101010001" not in text or "PASS" in text:
            raise RuntimeError("Incorrect negative trace")
    elif proc.returncode or "FATAL" in text:
        raise RuntimeError(f"{args[0]} exited with {proc.returncode}")
    return text


def check_xml(xml):
    cases = list(ET.parse(xml).iter("testcase"))
    if tuple(c.get("name") for c in cases) != CASES:
        raise RuntimeError("Missing or unexpected cocotb tests")
    for c in cases:
        if (c.get("classname") != "test_systolic_array" or not float(c.get("sim_time_ns", 0)) > 0
                or any(e.tag in {"failure", "error", "skipped"} for e in c)):
            raise RuntimeError(f"Bad XML test result: {c.attrib}")


def runtime(work):
    # Makefile and cocotb call iverilog/vvp by name. Redirect both to the
    # project's portable installation without changing any global PATH.
    (work / "bin").mkdir()
    for name, flag in (("iverilog", "-B"), ("vvp", "-M")):
        wrapper = work / "bin" / name
        wrapper.write_text(f'#!/bin/sh\nexec "$IVROOT/bin/{name}" {flag} "$IVL" "$@"\n')
        wrapper.chmod(0o755)
    return dict(PATH=f"{work}/bin:{PYTHON}/bin:/usr/bin:/bin", HOME=str(work), TMPDIR=str(work),
                IVROOT=str(IV), IVL=str(IVL), LD_LIBRARY_PATH=str(IV / "lib"),
                LANG="C.UTF-8", PYTHONNOUSERSITE="1",
                PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1",
                COCOTB_RANDOM_SEED="0", COCOTB_ANSI_OUTPUT="0",
                LIBPYTHON_LOC=str(PYTHON / "lib/libpython3.11.so.1.0"))


def correct_rounding(work, log):
    # Arithmetic shift is floor division. At a negative half-way point
    # adding 127 instead of 128 keeps the more negative integer. Widen
    # the addition first to avoid wrapping the maximum 34-bit value.
    edit_copy(work / RTL[-1],
              "reg signed [PSUM_WIDTH-1:0] shifted;",
              "reg signed [PSUM_WIDTH:0] extended, shifted;", log)
    edit_copy(work / RTL[-1],
              "shifted = (wide + (1 <<< 7)) >>> 8;",
              "extended = {wide[PSUM_WIDTH-1], wide};\n"
              "            shifted = (extended + (wide < 0 ? 35'sd127 : 35'sd128)) >>> 8;", log)
    # Independently round the absolute magnitude, then restore the sign.
    edit_copy(work / "model/golden_model.py",
              "rounded = (wide + (1 << (Q_FRAC_BITS - 1))) >> Q_FRAC_BITS",
              "scale = 1 << Q_FRAC_BITS\n"
              "    magnitude = (abs(int(wide)) + scale // 2) // scale\n"
              "    rounded = -magnitude if wide < 0 else magnitude", log)


def run(work, log, fault, upstream):
    print(f"{SOURCE['repo']} @ {SOURCE['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    for rel, data in verified_sources():
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        # A new /mnt drive file may be timestamped ahead of WSL's clock.
        # Use a fixed past mtime only on temporary inputs. No build is reused.
        os.utime(path, (946684800, 946684800))
    for name in ("stream_checks.sv", "rounding.py"):
        (work / name).write_bytes((ROOT / name).read_bytes())
    if not upstream:
        correct_rounding(work, log)
    if not (IV / "bin/iverilog").is_file():
        raise RuntimeError("Install the simulator first. See labs/newrtl/README.md")
    env = runtime(work)
    iv = [IV / "bin/iverilog", "-B", IVL]
    vvp = [IV / "bin/vvp", "-M", IVL]
    if fault:
        edit_copy(work / RTL[-1], "s_axis_weight_tvalid : !out_blocked;",
                  "s_axis_weight_tvalid : 1'b1;", log)
    else:
        result = command(work, env, log, ["make", "-C", "sim", "unit"])
        for name, count in BENCHES:
            expected = f"{name.upper()} TB: PASS ({count} checks)"
            if result.splitlines().count(expected) != 1:
                raise RuntimeError("Incorrect Verilog result: " + name)
            print(expected)
        python = PYTHON / "bin/python3"
        versions = command(work, env, log, [python, "-c", "import sys, cocotb, numpy; "
                          "print(sys.version.split()[0], cocotb.__version__, numpy.__version__)"])
        if versions.strip() != "3.11.13 2.0.1 1.26.4":
            raise RuntimeError("Unexpected Python, cocotb or NumPy version")
        model = command(work, env, log, [python, "model/golden_model.py"])
        if "golden_model.py self-check: PASS" not in model:
            raise RuntimeError("Missing model self-check")
        bounds = command(work, env, log, [python, "rounding.py"] + (["--upstream"] if upstream else []))
        if bounds.strip() != "MODEL boundaries=16 negative_ties=" + ("0,-1" if upstream else "-1,-2"):
            raise RuntimeError("Missing model boundary checks")
        # Use the current 2.0 keyword without modifying the source archive.
        edit_copy(work / "cocotb/run_tests.py", "verilog_sources=sources", "sources=sources", log)
        xml = work / "cocotb/results.xml"
        out = command(work, env, log, [python, "cocotb/run_tests.py"])
        check_xml(xml)
        for marker in ("Icarus Verilog version 12.0", "TESTS=3 PASS=3 FAIL=0 SKIP=0",
                       "directed_identity_adjacent: PASS", "randomized_matmul: PASS (20/20 trials",
                       "randomized_saturating: PASS (10/10 trials"):
            if out.count(marker) != 1:
                raise RuntimeError("Missing or repeated marker: " + marker)
        print("PASS cocotb | " + ", ".join(CASES))
        print("\nXML results\n" + xml.read_text(), file=log)
    command(work, env, log, iv + ["-g2012", "-s", "stream_checks", "-o", "checks.vvp"] +
            RTL + ["stream_checks.sv"])
    freeze = command(work, env, log, vvp + ["checks.vvp"], negative=fault)
    if fault:
        print(freeze.strip())
        return "DETECTED systolic | " + FAULT
    ties = command(work, env, log, vvp + ["checks.vvp", "+ties"] +
                   (["+observe_upstream"] if upstream else []))
    if freeze.count(FREEZE) != 1 or ties.count(MISMATCH if upstream else TIES) != 1:
        raise RuntimeError("Missing supplemental test results")
    if not upstream and "SATURATION PASS limits=4" not in ties:
        raise RuntimeError("Missing wide-accumulator saturation checks")
    print(freeze.strip())
    print(ties.strip())
    return OBSERVED if upstream else SUMMARY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["systolic"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fault", action="store_true")
    mode.add_argument("--upstream", action="store_true")
    args = parser.parse_args()
    if os.name == "nt":
        cmd = ["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3", "-B", "-s",
               "run.py", "systolic"]
        switches = ["--fault"] if args.fault else ["--upstream"] if args.upstream else []
        return subprocess.call(cmd + switches, cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dest = runs / ("systolic.fault.log" if args.fault else
                   "systolic.upstream.log" if args.upstream else "systolic.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="sim-") as tmp:
        logpath = Path(tmp) / "run.log"
        with logpath.open("w", encoding="utf-8") as log:
            try:
                status = run(Path(tmp), log, args.fault, args.upstream)
            except Exception as exc:
                status = f"FAIL systolic | {exc}"
            print(status, file=log)
        logpath.replace(dest)
    if status.startswith("FAIL"):
        print(dest.read_text(encoding="utf-8")[-1200:], file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
