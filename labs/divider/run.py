"""Verify the pinned unsigned divider, compare unadapted RTL or detect a broken comparator."""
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
LABS = next(base / "labs" for base in ROOT.parents if (base / "labs/rtl").is_dir())
META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
IV = LABS / "newrtl/.runtime/icarus"
VENV = LABS / "rtl/.venv"
VL = LABS / "compute/.runtime/usr"
WIDTHS = (2, 4, 8)
TRACE = "TRACE PASS 13=4*3+1 busy_request_ignored=1"
RESET = "RESET PASS interrupted=13/3 stale_done=0 restarted=15/4 q=3 r=3"
FAULT = "STEP_MISMATCH tick=2 expected_q=1 expected_r=0 got_q=0 got_r=3"
SUMMARY = "PASS divider | 6 tests | 0 failed | 0 skipped"
ORIGINAL = "OBSERVED divider | original RTL | 6 tests | 0 failed | 0 skipped"
SELECT_NOTICE = "sorry: constant selects in always_* processes are not currently supported (all bits will be included)."


def verified_sources():
    for rel, digest in META["files"].items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Unsafe source path")
        data = (ROOT / "vendor/divider" / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected source: {rel}")
        yield rel, data


def substitute(path, before, after, log):
    data = path.read_text()
    if data.count(before) != 1:
        raise ValueError(f"Expected a single occurrence of {before!r}")
    path.write_text(data.replace(before, after))
    print(f"Scratch only: {path.name} {before!r} => {after!r}", file=log)


def prepare(work, log, raw, fault):
    for rel, data in verified_sources():
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    (work / "probes.sv").write_bytes((ROOT / "probes.sv").read_bytes())
    (work / "scale.f").write_text("+timescale+1ns/1ps\n")
    src = work / "rtl/divider.sv"
    if not raw:
        # Keep the same low bits, while making both implicit width reductions
        # explicit. The counter width is sufficient to represent D_WIDTH.
        substitute(src, "count_d    = D_WIDTH;", "count_d    = D_WIDTH[$clog2(D_WIDTH+1)-1:0];", log)
        substitute(src, "accum_d    = next_accum - {1'b0, divisor_q};",
                   "accum_d    = D_WIDTH'(next_accum - {1'b0, divisor_q});", log)
    if fault:
        substitute(src, "next_accum >= {1'b0, divisor_q}", "next_accum > {1'b0, divisor_q}", log)
    return dict(PATH=f"{VENV}/bin:/usr/bin:/bin", LANG="C.UTF-8", HOME=str(work),
                TMPDIR=str(work), LD_LIBRARY_PATH=str(IV / "lib"), PYTHONHASHSEED="0",
                PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
                VIRTUAL_ENV=str(VENV), PYTHONPATH=f"{work}/tb",
                VERILATOR_ROOT=str(VL / "share/verilator"))


def command(work, env, log, args, *, raw_compile=False, negative=False):
    argv = list(map(str, args))
    print("\n$ " + " ".join(argv), file=log, flush=True)
    proc = subprocess.run(argv, cwd=work, env=env, text=True, timeout=90,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = proc.stdout
    log.write(out)
    log.flush()
    if raw_compile:
        # Original RTL only. Preserve the three exact Icarus 12 notices about
        # the implicit sensitivity list. No diagnostic is allowed otherwise.
        expected = "rtl/divider.sv:33: " + SELECT_NOTICE
        if proc.returncode or out.splitlines() != [expected] * 3:
            raise RuntimeError("Unexpected original RTL diagnostic")
        return out
    if re.search(r"(?i)\b(?:warning|error|critical|traceback|sorry|failed|fail)\b(?![= ]0)|DeprecationWarning", out):
        raise RuntimeError(f"Unexpected diagnostic from {argv[0]}")
    if negative:
        if (proc.returncode != 1 or out.count("FATAL:") != 1 or "PASS" in out or
                not re.search(r"FATAL: probes\.sv:\d+: " + re.escape(FAULT), out) or
                "TRACE tick=1 count=3 q=0 r=1 done=0" not in out or
                "TRACE tick=2 count=2 q=0 r=3 done=0" not in out):
            raise RuntimeError("Did not detect the intended second-cycle error")
    elif proc.returncode or "FATAL:" in out:
        raise RuntimeError(f"{argv[0]} exited with {proc.returncode}")
    return out


def check_xml(xml):
    cases = list(ET.parse(xml).iter("testcase"))
    if (len(cases) != 1 or cases[0].get("classname") != "test_divider" or
            cases[0].get("name") != "test_divider" or
            not float(cases[0].get("sim_time_ns", "0")) >= 1440 or
            any(elem.tag in {"failed", "failure", "error", "skipped"} for elem in cases[0])):
        raise RuntimeError("Bad upstream XML or incomplete simulation")


def run(work, log, raw, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    env = prepare(work, log, raw, fault)
    if not all(path.is_file() for path in (IV / "bin/iverilog", VL / "bin/verilator_bin", VENV / "bin/python3")):
        raise RuntimeError("Prepare the shared runtimes first. See README.md")
    sim = [IV / "bin/vvp", "-M", IV / "lib/ivl"]
    iv = [IV / "bin/iverilog", "-B", IV / "lib/ivl", "-g2012", "-DDISABLE_WAVES", "-f", "scale.f"]
    rtl = "rtl/divider.sv"
    if not raw:
        if not fault:
            lint = VL / "bin/verilator_bin"
            if "Verilator 4.038" not in command(work, env, log, [lint, "--version"]):
                raise RuntimeError("Wrong Verilator version")
            for width in WIDTHS:
                command(work, env, log, [lint, "--lint-only", "-Wall", "-DDISABLE_WAVES",
                                         "--top-module", "divider", f"-GD_WIDTH={width}", rtl])
                print(f"LINT PASS width={width}", file=log)
        # Icarus 12 expands a constant bit-select sensitivity list to full
        # vectors in always_comb. Use @* only in the simulation copy.
        substitute(work / rtl, "always_comb begin", "always @* begin", log)
    if not fault:
        command(work, env, log, iv + ["-s", "divider", "-o", "dut.vvp", rtl], raw_compile=raw)
        xml = work / "upstream.xml"
        coenv = dict(env, MODULE="test_divider", TOPLEVEL="divider", TOPLEVEL_LANG="verilog",
                     COCOTB_ANSI_OUTPUT="0", RANDOM_SEED="0", COCOTB_RESULTS_FILE=str(xml),
                     LIBPYTHON_LOC="/usr/lib/x86_64-linux-gnu/libpython3.8.so.1.0")
        output = command(work, coenv, log, sim + ["-M", VENV / "lib/python3.8/site-packages/cocotb/libs",
                         "-m", "libcocotbvpi_icarus", "dut.vvp"])
        check_xml(xml)
        for marker in ("TESTS=1 PASS=1 FAIL=0 SKIP=0", "Icarus Verilog version 12.0",
                       "Running tests with cocotb v1.9.2"):
            if output.count(marker) != 1:
                raise RuntimeError("Missing cocotb marker: " + marker)
        print("\nXML results\n" + xml.read_text(), file=log)
        print("UPSTREAM PASS test_divider width=4 valid_pairs=240", file=log)
        print("UPSTREAM PASS test_divider width=4 valid_pairs=240")
    for width in ((4,) if fault else WIDTHS):
        exe = f"probe{width}.vvp"
        command(work, env, log, iv + ["-s", "probes", f"-Pprobes.W={width}", "-o", exe,
                                     rtl, "probes.sv"], raw_compile=raw)
        if fault:
            print(command(work, env, log, sim + [exe, "+trace"], negative=True).strip())
            return "DETECTED divider | " + FAULT
        pairs = (1 << width) * ((1 << width) - 1)
        tests = [("+sweep", f"SWEEP PASS width={width} pairs={pairs} latency={width}")]
        if width == 4:
            tests += [("+trace", TRACE), ("+abort", RESET)]
        for flag, marker in tests:
            out = command(work, env, log, sim + [exe, flag])
            if out.count(marker) != 1:
                raise RuntimeError("Missing probe marker: " + marker)
            print(out.strip())
    return ORIGINAL if raw else SUMMARY


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["divider"])
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--fault", action="store_true")
    mode.add_argument("--upstream", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        option = ["--fault"] if args.fault else ["--upstream"] if args.upstream else []
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", "divider"] + option, cwd=ROOT)
    folder = ROOT / ".runs"
    folder.mkdir(exist_ok=True)
    dest = folder / ("divider.fault.log" if args.fault else
                     "divider.upstream.log" if args.upstream else "divider.log")
    with tempfile.TemporaryDirectory(dir=folder, prefix="div-") as sub:
        tmp = Path(sub) / "run.log"
        with tmp.open("w", encoding="utf-8") as log:
            try:
                status = run(Path(sub), log, args.upstream, args.fault)
            except Exception as exc:
                status = f"FAIL divider | {exc}"
            print(status, file=log)
        tmp.replace(dest)
    if status.startswith("FAIL"):
        print(dest.read_text(encoding="utf-8")[-1300:], file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
