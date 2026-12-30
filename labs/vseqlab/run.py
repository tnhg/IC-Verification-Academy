"""Rebuild the UVM dual-sequencer XSim testbench and verify both runs of each selected case."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from audit import ROOT, BUILD_CMDS, SIM, IDS, audit, header, load_cases, pair, plusargs, sha, sources, summary

BUILD = ROOT/".build"


def launch(command, work):
    binary = shutil.which(command[0])
    if not binary:
        raise RuntimeError(f"Add Vivado bin to PATH. Missing {command[0]}.")
    env = os.environ.copy()
    env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    process = subprocess.run([binary, *command[1:]], cwd=work, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    text = process.stdout.decode("utf8", "backslashreplace").replace("\r", "")
    for prefix in (str(work), work.as_posix()):
        text = text.replace(prefix + "/", "").replace(prefix + "\\", "")
    text = re.sub(r"(?m)^(UVM_\w+) \S*:.*?[/\\]xlnx_uvm_package\.sv\(",
                  r"\1 <uvm>/xlnx_uvm_package.sv(", text)
    text = re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]xlnx_uvm_package\.sv',
                  "<uvm>/xlnx_uvm_package.sv", text)
    text = re.sub(r"(?m)^Running: .+?[/\\]xelab\.exe ", "Running: xelab ", text)
    text = re.sub(r"(?m)[ \t]+$", "", text)
    log = "$ " + " ".join(command) + "\n" + text.rstrip() + f"\nEXIT {process.returncode}\n"
    if process.returncode != 0:
        (BUILD/"failed.log").write_bytes(log.encode("utf8"))
        raise RuntimeError(f"{command[0]} failed. See {BUILD/'failed.log'}")
    return log


def simulate(cases, record):
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vsq-", dir=BUILD) as directory:
        work = Path(directory)
        for name, data in sources().items():
            (work/name).parent.mkdir(exist_ok=True, parents=True)
            (work/name).write_bytes(data)
        common = header() + "".join(launch(cmd, work) for cmd in BUILD_CMDS)
        verified = {}
        for case in cases:
            key = case["id"]
            records = []
            for fault in (False, True):
                # XSim's argument file preserves the equals sign under Windows.
                args = plusargs(key, fault)
                (work/"test.args").write_bytes(args.encode("ascii"))
                text = common + "test.args\n" + args + launch(SIM, work)
                path = case["faultLog" if fault else "log"]
                buf = text.encode("utf8")
                tmp = work/Path(path).name
                tmp.write_bytes(buf)
                tmp.replace(BUILD/tmp.name)
                records.append(text)
                verified[path] = buf
            pair(case, records, archived=record)
            print(summary(case), flush=True)
        if record:
            (ROOT/"logs").mkdir(exist_ok=True)
            manifest = {p: sha(data) for p, data in verified.items()}
            verified["evidence.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf8")
            for path, data in verified.items():
                tmp = work/Path(path).name
                tmp.write_bytes(data)
                tmp.replace(ROOT/path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=["all", *IDS])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--record", action="store_true")
    args = parser.parse_args()
    if args.record and args.id != "all":
        parser.error("Use all --record to keep one shared build across all six logs.")
    chosen = [c for c in load_cases() if args.id in ("all", c["id"])]
    if args.audit:
        for case in chosen:
            audit(case)
            print(summary(case))
    else:
        simulate(chosen, args.record)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"ERROR vseqlab {exc}")
