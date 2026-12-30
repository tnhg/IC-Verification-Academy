"""Replay native FIR verification and a transaction-based independent probe."""
from pathlib import Path
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
from setup_tools import ROOT, IV, VVP, ORIGIN, MUTANT, MUT_SHA, RTL, check, digest, stage, shell, yosys
from oracle import DEMO, plan
import mapping

SHORT = ["make test COUNT=300", "make -f Makefile.de2 example", "make -f Makefile.de2 pipeline"]
FULL = [
    "make clean", "make all", "make test", "make wave COUNT=300", "make wave",
    "make -f Makefile.de2 check",
    "python3 examples/run_stream.py examples/samples.txt --out build/file-stream.csv",
    "python3 examples/run_stream.py examples/samples.txt --out build/tail.csv --flush-tail"
]
COMPILE = "iverilog -g2012 -s probe -o probe.vvp probe.sv " + RTL


def capture(work, log, fault, full):
    repo = stage(work, fault)
    env = shell(work)
    print(ORIGIN, IV, VVP, "Python 3.11.13", sep="\n", file=log)
    print("UTC", datetime.datetime.now(datetime.timezone.utc).isoformat(), file=log)
    if fault:
        print("MUTANT", MUTANT, RTL, MUT_SHA, file=log)

    def call(command, code=0, timeout=60):
        print("$", command, file=log, flush=True)
        r = subprocess.run(command.split(), cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        print("EXIT", r.returncode, file=log, flush=True)
        check(r.returncode == code, "Unexpected exit for " + command)

    if full:
        import viewer
        list(viewer.packages())
        yosys(work, env, log)
        for cmd in FULL:
            call(cmd, timeout=280)
            if cmd.startswith("make wave"):
                vcd = (repo / "build/fir4.vcd").read_bytes()
                body = vcd.split(b"$enddefinitions $end", 1)[1]
                print("VCD", len(vcd), digest(body), file=log, flush=True)
                if cmd == "make wave":
                    viewer.measure(work, env.copy(), log)
            if cmd == "make -f Makefile.de2 check":
                raw = mapping.snapshot(repo / "build/basys3-synth.json")
                data = (json.dumps(raw, sort_keys=True, indent=2) + "\n").encode()
                print(mapping.verify(raw), file=log)
                print("SNAPSHOT", digest(data), file=log)
                (ROOT / ".runs/rom.json").write_bytes(data)
            if cmd.startswith("python3"):
                target = repo / cmd.split()[4]
                print("CSV", target.name, file=log)
                print(target.read_text().rstrip(), file=log)
        return

    if not fault:
        for command in SHORT:
            call(command)
    vectors = plan(fault)
    (repo / "probe.sv").write_bytes((ROOT / "probe.sv").read_bytes())
    stimulus = "".join(vectors.lines).encode()
    (repo / "probe.txt").write_bytes(stimulus)
    print("INPUT", len(vectors.lines), digest(stimulus), file=log)
    call(COMPILE)
    call(f"vvp probe.vvp +rows={len(vectors.lines)} +show={len(DEMO)}", int(fault))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", choices=["fir4"])
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--fault", action="store_true")
    mode.add_argument("--full", action="store_true")
    args = p.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3", "-B", "-s",
                                "run.py", *sys.argv[1:]], cwd=ROOT)
    name = "full" if args.full else ("fir4.fault" if args.fault else "fir4")
    path = ROOT / ".runs" / (name + ".log")
    path.parent.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="fir4-", dir="/tmp") as tmp:
            with path.open("w", encoding="utf8") as f:
                capture(Path(tmp), f, args.fault, args.full)
        from checks import validate, validate_full
        data = path.read_text("utf8")
        if args.full:
            result = validate_full(data, path.with_name("rom.json").read_bytes())
        else:
            result = validate(data, args.fault)
        if not args.fault:
            board = ROOT.parents[1] / "research/round30/fir-board/simulate.py"
            subprocess.run([sys.executable, "-B", "-s", str(board), "--compact"], check=True, timeout=240)
        with path.open("a", encoding="utf8") as log:
            print(result, file=log)
        print(result)
        return 0
    except Exception as exc:
        print("FAIL fir4", exc, "Log:", path, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
