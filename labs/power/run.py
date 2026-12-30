"""Run original make test + make synth and all four independent probes, or one isolated fault."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT, META, IV, VVP, YOSYS, VERILATOR, UPSTREAM, SYNTH, PROBES, BUILD, SVA, PLAY,
                    MUTATION, SUMMARY, DETECTED, require, sources, clean, check_synth, check_matrix, check_trace)

IV_ROOT = ROOT.parent / "newrtl/.runtime/icarus"
OLD = b"if(power_good) begin"
NEW = b"if(power_good && phase_timer < timeout_limit - 1'b1) begin"


def prepare(work, log, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    for rel, raw in sources():
        if fault and rel == "rtl/power_island_fsm.sv":
            require(raw.count(OLD) == 1, "Mutation point not unique")
            print(MUTATION, file=log)
            raw = raw.replace(OLD, NEW)
        dst = work / rel
        dst.parent.mkdir(exist_ok=True, parents=True)
        dst.write_bytes(raw)
    for name in ("timeline.sv", "deadline.sv", "matrix.sv", "interlock.sv"):
        shutil.copyfile(ROOT / name, work / name)
    sva = work / "sva"
    sva.mkdir()
    shutil.copyfile(work / "rtl/power_island_fsm.sv", sva / "power_island_fsm.sv")
    shutil.copyfile(work / "timeline.sv", sva / "timeline.sv")
    if fault:
        return None
    tools = work / "bin"
    tools.mkdir()
    env = dict(HOME=str(work), TMPDIR=str(work), PATH=f"{tools}:/usr/bin:/bin", LANG="C.UTF-8",
               IV=str(IV_ROOT), LD_LIBRARY_PATH=str(IV_ROOT / "lib"), PYTHONNOUSERSITE="1",
               PYTHONDONTWRITEBYTECODE="1")
    for name, arg in (("iverilog", "-B"), ("vvp", "-M")):
        require((IV_ROOT / "bin" / name).is_file(), "See labs/newrtl/setup.sh for Icarus")
        exe = tools / name
        exe.write_text(f'#!/bin/sh\nexec "$IV/bin/{name}" {arg} "$IV/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        result = subprocess.check_output([name, "-V"], cwd=work, env=env, text=True,
                                         stderr=subprocess.STDOUT, timeout=20)
        clean(result)
        version = result.splitlines()[0]
        require(version == (IV if name == "iverilog" else VVP), "Wrong Icarus")
        print(version, file=log)
    sys.path.insert(0, str(ROOT.parent / "apbtimer"))
    from extras import extract
    extract(work, env, log)
    return env


def run(work, outdir, log, fault):
    env = prepare(work, log, fault)

    def command(line, expected=0):
        print("\n$ " + line, file=log, flush=True)
        proc = subprocess.Popen(line.split(), cwd=work, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=120)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        log.write(out)
        print(f"EXIT {proc.returncode}", file=log, flush=True)
        require(proc.returncode == expected, f"Unexpected exit {proc.returncode}: {line}")
        if expected == 0:
            clean(out)
        return out

    if not fault:
        require(command("yosys -V").strip() == YOSYS, "Wrong Yosys")
        require(command("make test") == UPSTREAM, "Upstream test mismatch")
        report = command("make synth")
        require(report == SYNTH + (work / "build/synthesis.log").read_text("utf-8"),
                "Inconsistent synthesis transcript")
        receipt = check_synth(report)
        print(receipt, file=log)
        print(receipt, flush=True)
        for name, expected in PROBES.items():
            command(BUILD.format(name))
            result = command(f"vvp -N {name}.vvp")
            require(result == expected, "Unexpected probe result: " + name)
            if name == "matrix":
                raw = (work / "transitions.txt").read_bytes()
                receipt = check_matrix(raw)
                (outdir / "transitions.txt").write_bytes(raw)
                print(receipt, file=log)
            else:
                receipt = result.splitlines()[-2]
            print(receipt, flush=True)

    # Keep Verilator's ELF loader and C++ toolchain separate from the Yosys build.
    sys.path.insert(0, str(ROOT.parent / "nmea"))
    from runtime import unpack
    work = work / "sva"
    env = unpack(work, log)
    require(command("verilator --version").strip() == VERILATOR, "Wrong Verilator")
    require(command("g++ -dumpfullversion").strip() == "10.5.0", "Wrong compiler")
    command(SVA)
    check_trace(command(PLAY, -6 if fault else 0), fault)
    return DETECTED if fault else SUMMARY


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["power"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dst = runs / ("power.fault.log" if args.fault else "power.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as d:
        outdir = Path(d)
        temp = outdir / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="power-", dir="/tmp") as work:
                    verdict = run(Path(work), outdir, log, args.fault)
            except Exception as exc:
                verdict = "FAIL power | " + repr(exc)
            print(verdict, file=log)
        if verdict == SUMMARY:
            (outdir / "transitions.txt").replace(runs / "transitions.txt")
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1500:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
