"""Run the complete Icarus regression and APB timer probes. Optionally add the CI synthesis jobs."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

from checks import CASES, MISMATCH, check_trace, clean, inspect_vcd, require
from extras import ROOT, extract

IV = ROOT.parent / "newrtl/.runtime/icarus"
META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
RTL = "rtl/soc_top.sv"
OLD = b"if (count <= 1) begin"
NEW = (b"if (timer_sel && commit && offset == 0) count <= pwdata;\n"
       b"                else if (count <= 1) begin")
PLOTS = ("write", "read", "gpio", "errors", "timer", "reset")
SUMMARY = "PASS apbtimer | upstream complete | 4 independent probes"
DETECTED = "DETECTED apbtimer | COUNT_MISMATCH tick=14 expected=3 got=5"
UPSTREAM = ("PASS writes=337 reads=332 APB completions=669 wait cycles=1294\n"
            "tb/tb.sv:176: $finish called at 73820000 (1ps)")
YOSYS = "Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)"
SYNTH = [("synth", "netlist", 5784), ("xc7", "xc7", 1205)]
BUILD = "iverilog -Wall -g2012 -s {0} -o {0}.vvp rtl/bridge.sv rtl/soc_top.sv {0}.sv"
PLAY = "vvp -N timeline.vvp"


def sources():
    for rel, digest in META["files"].items():
        require(not Path(rel).is_absolute() and ".." not in Path(rel).parts, "Unsafe vendor path")
        data = (ROOT / "vendor/apbtimer" / rel).read_bytes()
        require(sha256(data).hexdigest() == digest, "Wrong source: " + rel)
        yield rel, data


def prepare(work, log, fault):
    for rel, data in sources():
        if fault and rel == RTL:
            require(data.count(OLD) == 1, "Mutation point not unique")
            print("Scratch only: " + RTL + " running RELOAD write restarts COUNT", file=log)
            data = data.replace(OLD, NEW)
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    for name in ("timeline.sv", "boundary.sv"):
        (work / name).write_bytes((ROOT / name).read_bytes())
    tools = work / "bin"
    tools.mkdir()
    env = dict(HOME=str(work), TMPDIR=str(work), LANG="C.UTF-8", PATH=f"{tools}:/usr/bin:/bin",
               IV=str(IV), LD_LIBRARY_PATH=str(IV / "lib"), PYTHONDONTWRITEBYTECODE="1",
               PYTHONNOUSERSITE="1", PYTHONHASHSEED="0")
    for name, flag in (("iverilog", "-B"), ("vvp", "-M")):
        require((IV / "bin" / name).is_file(), "Missing runtime. See labs/newrtl/setup.sh")
        run = tools / name
        run.write_text(f'#!/bin/sh\nexec "$IV/bin/{name}" {flag} "$IV/lib/ivl" "$@"\n')
        run.chmod(0o755)
        ver = subprocess.check_output([name, "-V"], cwd=work, env=env, text=True,
                                      stderr=subprocess.STDOUT, timeout=20)
        require("version 12.0 (stable)" in ver and "Unable" not in ver, "Wrong Icarus")
        print(ver.splitlines()[0], file=log)
    return env


def read_synth(work, log):
    for name, out, cells in SYNTH:
        raw = (work / f"build/{name}.log").read_text(encoding="utf-8")
        require(not re.search(r"(?im)^(?:warning|error|fatal):", raw), "Synthesis diagnostic")
        start = raw.rindex("4. Executing CHECK pass")
        tail = raw[start:]
        require("Found and reported 0 problems." in tail and YOSYS in tail and
                int(re.findall(r"Number of cells:\s+(\d+)", tail)[-1]) == cells, "Unexpected " + name)
        netlist = (work / f"build/{out}.json").read_bytes()
        modules = json.loads(netlist)["modules"]
        actual = sum(len(modules[m]["cells"]) for m in ("soc_top", "bridge")) - 1
        require(actual == cells, "Cell accounting mismatch")
        print(f"REPORT {name} cells={cells} json_sha256={sha256(netlist).hexdigest()}", file=log)
        print(tail, file=log)


def run(work, log, fault, full):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    env = prepare(work, log, fault)

    def command(line, code=0):
        print("\n$ " + line, file=log, flush=True)
        proc = subprocess.Popen(line.split(), cwd=work, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=180)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        log.write(out)
        print(f"EXIT {proc.returncode}", file=log, flush=True)
        require(proc.returncode == code, f"Unexpected status {proc.returncode}: {line}")
        clean(out.replace(MISMATCH, "") if code else out)
        return out

    if not fault:
        # Remove the six included outputs only in this temporary copy. The
        # upstream script must recreate every one from the fresh VCD.
        for plot in PLOTS:
            (work / f"docs/{plot}.svg").unlink()
        report = command("make figures")
        require(report.count(UPSTREAM) == 1 and "python3 scripts/trace.py" in report, "Incomplete regression")
        wave = (work / "build/soc.vcd").read_bytes()
        print(inspect_vcd(wave), file=log)
        print(f"VCD bytes={len(wave)} sha256={sha256(wave).hexdigest()}", file=log)
        for plot in PLOTS:
            path = f"docs/{plot}.svg"
            digest = sha256((work / path).read_bytes()).hexdigest()
            require(digest == META["files"][path], "Waveform differs: " + path)
            print("REGENERATED", path, digest, file=log)
        print(UPSTREAM.splitlines()[0])
        if full:
            extract(work, env, log)
            require(command("yosys -V").strip() == YOSYS, "Wrong synthesis version")
            command("make synth xc7")
            read_synth(work, log)
        command(BUILD.format("boundary"))
        for case, (verdict, stamp) in CASES.items():
            result = command("vvp -N boundary.vvp +" + case)
            require(result == f"{verdict}\nboundary.sv:113: $finish called at {stamp} (1ps)\n", case)
            print(verdict)
    command(BUILD.format("timeline"))
    trace = command(PLAY, 1 if fault else 0)
    check_trace(trace, fault)
    return DETECTED if fault else SUMMARY


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["apbtimer"])
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--fault", action="store_true")
    mode.add_argument("--all", action="store_true", help="include generic and Xilinx 7-series synthesis")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    suffix = ".fault" if args.fault else ".all" if args.all else ""
    dst = runs / f"apbtimer{suffix}.log"
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as folder:
        temp = Path(folder) / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="apbtimer-", dir="/tmp") as work:
                    verdict = run(Path(work), log, args.fault, args.all)
            except Exception as exc:
                verdict = "FAIL apbtimer | " + repr(exc)
            print(verdict, file=log)
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1600:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
