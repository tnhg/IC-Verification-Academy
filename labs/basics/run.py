"""Run the original PWM regression, then independent port-level checks."""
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

ROOT = Path(__file__).resolve().parent
SOURCE = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
IV = ROOT.parent / "bonus/.runtime/usr"
IVL = IV / "lib/x86_64-linux-gnu/ivl"
ORIGINAL = "pwm_out <= (counter < duty_reg);"
DELAYED = "pwm_out <= ((counter != 0) && (counter <= duty_reg));"
MISMATCH = "PHASE_MISMATCH width=8 duty=64 slot=0 expected=1 got=0"
PASS = "PASS pwm | 8 upstream + 3 independent = 11 tests | 0 failed | 0 skipped"
DETECTED = "DETECTED pwm | " + MISMATCH


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    for rel, digest in SOURCE["files"].items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Invalid path in source.json")
        data = (ROOT / "vendor/pwm" / rel).read_bytes()
        if sha(data) != digest:
            raise ValueError("Unexpected upstream change: " + rel)
        yield rel, data


def rtl_bytes(fault):
    data = dict(sources())["rtl/pwm.sv"]
    if data.count(ORIGINAL.encode()) != 1:
        raise ValueError("Unexpected RTL comparator")
    return data.replace(ORIGINAL.encode(), DELAYED.encode()) if fault else data


def upstream():
    yield "VCD info: dumpfile dump.vcd opened for output."
    for d in (0, 1, 64, 128, 192, 255):
        yield f"PASS: duty={d}  high={d}/256"
    for a, b in ((64, 192), (192, 64)):
        yield f"PASS: duty {a}->{b} at 128  current={a} next={b}"
    yield "--------------------------------"
    yield "ALL 8 TESTS PASSED"
    yield "--------------------------------"


def sweep():
    for d, nxt in [(i, (i+1) % 16) for i in range(16)] + [(0, 8), (3, 0)]:
        if (d, nxt) == (3, 0):
            yield "CHECK boundary PASS slots=272"
            yield "RESET before_edge=1 after_edge=0 reload=3"
        yield f"FRAME width=4 duty={d} next={nxt} high={d} first={0 if d else -1} last={d-1}"
        yield "SLOTS " + "1" * d + "0" * (16 - d)
    yield "CHECK sync_reset PASS"


def verify_output(case, lines):
    if case == "upstream":
        expected = list(upstream())
    elif case == "shape":
        expected = ["FRAME width=8 duty=64 next=192 high=64 first=0 last=63",
                    "FRAME width=8 duty=192 next=0 high=192 first=0 last=191",
                    "CHECK shape PASS slots=512"]
    elif case == "sweep":
        expected = list(sweep())
    elif case == "delayed":
        if (len(lines) == 3 and lines[0] == "FRAME width=8 duty=64 next=192 high=64 first=1 last=64"
                and re.fullmatch(r"FATAL: pulse_check\.sv:\d+: " + MISMATCH, lines[1])
                and lines[2].strip() == "Time: 2570000 Scope: pulse_check.frame"):
            return
        raise ValueError("Expected precisely one delayed pulse with the same high count")
    else:
        raise ValueError("Unknown case")
    if lines != expected:
        raise ValueError("Unexpected output for " + case)


def commands(fault):
    # Match upstream's make sim recipe. Both groups run the unchanged testbench.
    compile_args = ["iverilog", "-g2012", "-Wall"]
    yield None, compile_args + ["-o", "sim", "rtl/pwm.sv", "tb/tb_pwm.sv"]
    yield "upstream", ["vvp", "sim"]
    for width in ([8] if fault else [8, 4]):
        yield None, compile_args + ["-s", "pulse_check", f"-Ppulse_check.WIDTH={width}",
                                    "-o", "pulse", "rtl/pwm.sv", "pulse_check.sv"]
        case = "delayed" if fault else ("shape" if width == 8 else "sweep")
        yield case, ["vvp", "pulse"]


def simulate(work, out, fault):
    for rel, data in sources():
        target = work / rel
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)
    rtl = work / "rtl/pwm.sv"
    rtl.write_bytes(rtl_bytes(fault))
    checker = work / "pulse_check.sv"
    shutil.copyfile(ROOT / checker.name, checker)
    local = (IV / "bin/iverilog").is_file()
    env = dict(LANG="C", HOME=str(work), TMPDIR=str(work),
               PATH=f"{IV}/bin:/usr/bin:/bin" if local else os.environ["PATH"])
    flags = {"iverilog": ["-B", str(IVL)], "vvp": ["-M", str(IVL)]} if local else {}
    version = subprocess.check_output(["iverilog", *flags.get("iverilog", []), "-V"],
                                      cwd=work, env=env, stderr=subprocess.STDOUT,
                                      timeout=15, text=True).splitlines()[0]
    print(SOURCE["repo"], "@", SOURCE["commit"], file=out)
    print(datetime.now(timezone.utc).isoformat(), file=out)
    print(version, file=out)
    print("LIBRARY", "labs/bonus/.runtime (-B and -M)" if local else "system", file=out)
    print("RTL", DELAYED if fault else ORIGINAL, file=out)
    print("SHA256", sha(rtl.read_bytes()), "rtl/pwm.sv", file=out)
    print("SHA256", sha(checker.read_bytes()), checker.name, file=out)
    for case, args in commands(fault):
        print("$", *args, file=out, flush=True)
        result = subprocess.run([args[0], *flags.get(args[0], []), *args[1:]],
                                cwd=work, env=env, timeout=30, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out.write(result.stdout)
        print("EXIT", result.returncode, file=out)
        if result.returncode != int(case == "delayed"):
            raise RuntimeError("Wrong exit code for " + " ".join(args))
        if case:
            verify_output(case, result.stdout.splitlines())
            if case == "upstream":
                print("ALL 8 TESTS PASSED (upstream)")
            else:
                print(result.stdout.rstrip())
        elif result.stdout:
            raise RuntimeError("Unexpected compiler diagnostics")
    status = DETECTED if fault else PASS
    print(status, file=out)
    print(status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["pwm"])
    parser.add_argument("--fault", action="store_true", help="Delay each high pulse by one slot")
    args = parser.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "run.py", *sys.argv[1:]], cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    latest = runs / ("pwm.fault.log" if args.fault else "pwm.log")
    with tempfile.TemporaryDirectory(dir=runs) as tmp:
        work = Path(tmp)
        log = work / "run.log"
        try:
            with log.open("w", encoding="utf-8") as out:
                simulate(work, out, args.fault)
        except Exception as exc:
            print(log.read_text(encoding="utf-8")[-1200:], file=sys.stderr)
            print(f"FAIL pwm | {exc}", file=sys.stderr)
            return 1
        finally:
            log.replace(latest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
