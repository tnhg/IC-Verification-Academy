"""Run all four upstream CI seeds, compare the reset behavior, or detect a bad SRAI."""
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
META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
SHARED = ROOT.parent / "newrtl/.runtime"
IV = SHARED / "icarus"
PYTHON = SHARED / "python"
VL = ROOT / ".runtime/usr"
SEEDS = (0, 7, 42, 1234)
CASES = ("fibonacci_runs", "bubble_sort_runs", "random_lockstep")
EXPECTED = {0: (67, 531, 401), 7: (67, 533, 403), 42: (67, 521, 414), 1234: (67, 517, 409)}
RTL = ["rtl/rv32i_core.sv", "rtl/rv32i_soc.sv"]
SHIFT = "SHIFT PASS srai=fffffffe srli=3ffffffe x0=00000000"
LANES = "LANES PASS masks=0010,1100 word=ff808078"
RESET = "RESET PASS preserved=12345678 released=00000000"
BASELINE = "OBSERVED store during reset before first retire"
FAULT = "WRITEBACK pc=00000004 x2 expected=fffffffe got=3ffffffe"
SUMMARY = "PASS rv32i | 15 tests | 0 failed | 0 skipped"
OBSERVED = "OBSERVED rv32i | 12 upstream tests passed | reset-time store reproduced"


def verified_sources():
    for name, digest in META["files"].items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Unsafe source path")
        data = (ROOT / "vendor/rv32i" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Changed source: {name}")
        yield name, data


def adapt(path, before, after, log):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError(f"Expected one unique edit in {path}")
    path.write_text(text.replace(before, after))
    print(f"Scratch only: {path.name}: {before!r} => {after!r}", file=log)


def prepare(work, log, upstream, fault):
    for name, data in verified_sources():
        path = work / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    (work / "directed.sv").write_bytes((ROOT / "directed.sv").read_bytes())
    core = work / RTL[0]
    if not upstream:
        # A store at address zero must not hit the RAM during reset.
        # Hold both externally visible write enables low until release.
        adapt(core, "dmem_we   = is_store && !halted;",
              "dmem_we   = rst_n && is_store && !halted;", log)
        adapt(core, "&& (rd != 5'd0) && !halted;", "&& (rd != 5'd0) && rst_n && !halted;", log)
    if fault:
        adapt(core, "sra_v = sa >>> shamt;", "sra_v = sa >> shamt;", log)
    # Redirect Icarus in this process only. Never write to the shared tools.
    (work / "bin").mkdir()
    for name, flag in [("iverilog", "-B"), ("vvp", "-M")]:
        wrapper = work / "bin" / name
        wrapper.write_text(f'#!/bin/sh\nexec "$IV/bin/{name}" {flag} "$IV/lib/ivl" "$@"\n')
        wrapper.chmod(0o755)
    return dict(PATH=f"{work}/bin:{PYTHON}/bin:/usr/bin:/bin", HOME=str(work), TMPDIR=str(work),
                LANG="C.UTF-8", IV=str(IV), LD_LIBRARY_PATH=str(IV / "lib"),
                VERILATOR_ROOT=str(VL / "share/verilator"), PYTHONNOUSERSITE="1",
                PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0",
                PYTHONPATH=f"{work}/tb:{work}/model", COCOTB_ANSI_OUTPUT="0",
                LIBPYTHON_LOC=str(PYTHON / "lib/libpython3.11.so.1.0"))


def command(work, env, log, argv, negative=False):
    args = list(map(str, argv))
    print("\n$ " + " ".join(args), file=log, flush=True)
    proc = subprocess.run(args, env=env, cwd=work, text=True, stderr=subprocess.STDOUT,
                          stdout=subprocess.PIPE, timeout=60)
    out = proc.stdout
    log.write(out)
    log.flush()
    if re.search(r"(?i)\b(?:warning|error|critical|traceback|sorry|failed|fail)\b(?![= ]0)|DeprecationWarning", out):
        raise RuntimeError(f"Unexpected diagnostic: {args[0]}")
    if negative:
        if (proc.returncode != 1 or out.count("FATAL:") != 1 or
                not re.search(r"FATAL: directed\.sv:\d+: " + re.escape(FAULT), out)
                or "RETIRE pc=00000000 instr=ff800093 x1=fffffff8" not in out
                or "RETIRE pc=00000004 instr=4020d113 x2=3ffffffe" not in out or "PASS" in out):
            raise RuntimeError("Did not detect the intended arithmetic shift mismatch")
    elif proc.returncode or "FATAL:" in out:
        raise RuntimeError(f"{args[0]} exited with {proc.returncode}")
    return out


def check_xml(xml, seed):
    root = ET.parse(xml)
    seed_props = [p.get("value") for p in root.iter("property") if p.get("name") == "random_seed"]
    tests = list(root.iter("testcase"))
    if seed_props != [str(seed)] or tuple(t.get("name") for t in tests) != CASES:
        raise ValueError("Missing tests or wrong seed in cocotb XML")
    for test in tests:
        if (test.get("classname") != "test_core" or not float(test.get("sim_time_ns", 0)) > 0 or
                any(e.tag in {"failure", "error", "skipped"} for e in test)):
            raise ValueError(f"Bad XML test result: {test.attrib}")


def regression(work, env, log):
    # No change to program generation or assertions. Add one observation
    # only after the original comparisons of all registers and memory.
    adapt(work / "tb/run.py", "verilog_sources=[RTL", "sources=[RTL", log)
    adapt(work / "tb/test_core.py", "    return iss",
          '    print(f"LOCKSTEP words={len(words)} retired={len(got)} '
          'writes={sum(r[2] for r in got)} stores={sum(r[5] for r in got)} '
          'regs=32 dmem=1024")\n    return iss', log)
    xml = work / "tb/sim_build/results.xml"
    for seed in SEEDS:
        if xml.exists():
            xml.unlink()
        print(f"\nTB_SEED={seed}", file=log)
        local_env = dict(env, TB_SEED=str(seed), COCOTB_RANDOM_SEED=str(seed))
        out = command(work, local_env, log, [PYTHON / "bin/python3", "tb/run.py"])
        check_xml(xml, seed)
        for marker in ("TESTS=3 PASS=3 FAIL=0 SKIP=0", "Icarus Verilog version 12.0",
                       "Initialized cocotb v2.0.1"):
            if out.count(marker) != 1:
                raise RuntimeError(f"Bad cocotb summary at TB_SEED={seed}")
        rows = re.findall(r"LOCKSTEP words=(\d+) retired=(\d+) writes=(\d+) stores=(\d+) regs=32 dmem=1024", out)
        if (tuple(int(row[1]) for row in rows) != EXPECTED[seed] or
                tuple(int(row[0]) for row in rows) != (12, 40, 451)):
            raise RuntimeError(f"Incomplete retire evidence at TB_SEED={seed}")
        print(f"PASS TB_SEED={seed} | 3 programs | retired=" + ",".join(row[1] for row in rows))
        print("\nXML results\n" + xml.read_text(), file=log)


def run(work, log, upstream, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    env = prepare(work, log, upstream, fault)
    python = PYTHON / "bin/python3"
    if not python.is_file() or not (VL / "bin/verilator_bin").is_file():
        raise RuntimeError("Set up the simulator and lint tool. See labs/compute/README.md")
    if not fault:
        # Lint before applying the Icarus-only sensitivity-list adaptation.
        lint = VL / "bin/verilator_bin"
        if "Verilator 4.038" not in command(work, env, log, [lint, "--version"]):
            raise RuntimeError("Unexpected Verilator version")
        command(work, env, log, [lint, "--lint-only", "-Wall", "--top-module", "rv32i_soc"] + RTL)
        print("LINT PASS rv32i_soc -Wall", file=log)
        version = command(work, env, log, [python, "--version"])
        if version.strip() != "Python 3.11.13":
            raise RuntimeError("Unexpected Python version")
        command(work, env, log, [python, "tools/gen_program.py"])
        if (work / "rtl/program.mem").read_bytes() != (ROOT / "vendor/rv32i/rtl/program.mem").read_bytes():
            raise RuntimeError("ROM image does not match the fixed upstream assembler output")
    # The original 12 words are left intact. As in the testbench, fill the
    # remaining instruction space with ECALL before the initial readmemh.
    image = work / "rtl/program.mem"
    if len(image.read_text().splitlines()) != 12:
        raise RuntimeError("Unexpected ROM size")
    with image.open("a") as f:
        f.write("00000073\n" * 1012)
    print("ROM original=12 padding=1012 fill=ECALL", file=log)
    adapt(work / RTL[0], "logic [31:0] load_v;\n    always_comb begin",
          "logic [31:0] load_v;\n    always @* begin", log)
    if not fault:
        regression(work, env, log)
    command(work, env, log, ["iverilog", "-g2012", "-s", "directed", '-DPROGRAM_FILE="rtl/program.mem"',
                             "-o", "directed.vvp"] + RTL + ["directed.sv"])
    sim = ["vvp", "directed.vvp"]
    if fault:
        out = command(work, env, log, sim, negative=True)
        print(out.strip())
        return "DETECTED rv32i | " + FAULT
    tests = [(["+reset", "+observe"], BASELINE)] if upstream else [
        ([], SHIFT), (["+bytes"], LANES), (["+reset"], RESET)]
    for flags, marker in tests:
        out = command(work, env, log, sim + flags)
        if out.count(marker) != 1:
            raise RuntimeError("Missing directed result: " + marker)
        print(out.strip())
    return OBSERVED if upstream else SUMMARY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["rv32i"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upstream", action="store_true")
    mode.add_argument("--fault", action="store_true")
    args = parser.parse_args()
    if os.name == "nt":
        switches = ["--upstream"] if args.upstream else ["--fault"] if args.fault else []
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3", "-B", "-s",
                                "run.py", "rv32i"] + switches, cwd=ROOT)
    dest = ROOT / ".runs"
    dest.mkdir(exist_ok=True)
    logfile = dest / ("rv32i.fault.log" if args.fault else
                      "rv32i.upstream.log" if args.upstream else "rv32i.log")
    with tempfile.TemporaryDirectory(dir=dest, prefix="core-") as folder:
        tmp = Path(folder) / "run.log"
        with tmp.open("w", encoding="utf-8") as log:
            try:
                status = run(Path(folder), log, args.upstream, args.fault)
            except Exception as exc:
                status = f"FAIL rv32i | {exc}"
            print(status, file=log)
        tmp.replace(logfile)
    if status.startswith("FAIL"):
        print(logfile.read_text(encoding="utf-8")[-1100:], file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
