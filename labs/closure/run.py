"""Compile the bridge once and run one or all independent closure cases."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit import (COMMANDS, IDS, ROOT, arguments, audit, baseline, check, header, inputs,
                   load_cases)

BUILD = ROOT / ".build"


def invoke(command, work):
    tool, *args = command
    binary = shutil.which(tool)
    if binary is None:
        raise RuntimeError(f"Missing {tool}. Add the Vivado bin directory to PATH.")
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    result = subprocess.run([binary, *args], cwd=work, env=env, timeout=90,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = result.stdout.decode("utf-8", errors="backslashreplace").replace("\r", "")
    return result.returncode, "\n$ " + " ".join(command) + "\n" + text + "\n"


def report(case, trace, fault):
    if fault:
        print("DETECTED", case["id"], flush=True)
    else:
        # Return the measured row, never a row reconstructed from case metadata.
        print(trace, flush=True)
        print("PASS", case["id"], flush=True)


def simulate(cases, fault=False, record=False):
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="bridge-") as folder:
        work = Path(folder)
        data = inputs(fault)
        for filename, blob in data.items():
            (work / filename).write_bytes(blob)

        build = ""
        for cmd in COMMANDS[:2]:
            code, text = invoke(cmd, work)
            build += text
            if code:
                failed = BUILD / "compile-failure.log"
                failed.write_text(build, encoding="utf-8")
                raise RuntimeError(f"{cmd[0]} failed, see {failed}")

        for case in cases:
            # A new XSim process reloads the snapshot, including all probe counters.
            (work / "request.args").write_bytes(arguments(case).encode("ascii"))
            code, text = invoke(COMMANDS[2], work)
            filename = case["id"] + ("-fault.log" if fault else ".log")
            log = header(case, fault, data) + build + text
            temp = work / filename
            temp.write_bytes(log.encode("utf-8"))
            try:
                if code:
                    raise RuntimeError(f"xsim exited {code}, see {BUILD / filename}")
                trace = check(case, log, fault)
                if record:
                    (ROOT / "logs").mkdir(exist_ok=True)
                    archive = work / "verified.log"
                    shutil.copyfile(temp, archive)
                    archive.replace(ROOT / "logs" / filename)
            finally:
                temp.replace(BUILD / filename)
            report(case, trace, fault)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=["all", *sorted(IDS)])
    parser.add_argument("--fault", action="store_true", help="Mask SLVERR in a temporary copy")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", action="store_true", help="Replace only verified log files")
    mode.add_argument("--audit", action="store_true", help="Check archived logs without simulation")
    args = parser.parse_args()
    baseline()
    selected = [c for c in load_cases() if args.id in ("all", c["id"])]
    if args.audit:
        for c in selected:
            report(c, audit(c, args.fault), args.fault)
    else:
        simulate(selected, args.fault, args.record)


if __name__ == "__main__":
    main()
