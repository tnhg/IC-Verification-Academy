"""Run the two SystemVerilog scoreboards on the same ordered transaction stream."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit import COMMANDS, ROOT, SOURCE, audit, check, header, load_cases, stimulus, summary

BUILD = ROOT / ".build"


def simulate(case, record=False):
    name = case["id"]
    BUILD.mkdir(exist_ok=True)
    latest = BUILD / f"{name}.log"
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    with tempfile.TemporaryDirectory(dir=BUILD, prefix=f"{name}-") as folder:
        work = Path(folder)
        source, events = SOURCE.read_bytes(), stimulus(case)
        (work / "scoreboard.sv").write_bytes(source)
        (work / "events.svh").write_bytes(events)
        transcript = work / "transcript.txt"
        try:
            with transcript.open("w", encoding="utf-8", newline="\n") as out:
                out.write(header(case, source, events))
                for tool, *args in COMMANDS:
                    binary = shutil.which(tool)
                    if not binary:
                        raise RuntimeError(f"Missing {tool}. Add Vivado bin to PATH.")
                    print("\n$ " + " ".join([tool, *args]), file=out, flush=True)
                    status = subprocess.run(
                        [binary, *args], cwd=work, env=env, timeout=90,
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    text = status.stdout.decode("utf-8", errors="backslashreplace")
                    print(text.replace("\r\n", "\n").replace("\r", ""), file=out)
                    if status.returncode:
                        raise RuntimeError(f"{tool} failed, see {latest}")
            check(case, transcript.read_text(encoding="utf-8"))
            if record:
                (ROOT / "logs").mkdir(exist_ok=True)
                archive = work / "verified.log"
                shutil.copyfile(transcript, archive)
                archive.replace(ROOT / "logs" / f"{name}.log")
        finally:
            if transcript.exists():
                transcript.replace(latest)


def main():
    cases = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=["all", *[c["id"] for c in cases]])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--record", action="store_true", help="Replace archives after successful checks")
    group.add_argument("--audit", action="store_true", help="Check archived logs without XSim")
    args = parser.parse_args()
    for case in cases:
        if args.id in ("all", case["id"]):
            if args.audit:
                audit(case)
            else:
                simulate(case, args.record)
            print(summary(case), flush=True)


if __name__ == "__main__":
    main()
