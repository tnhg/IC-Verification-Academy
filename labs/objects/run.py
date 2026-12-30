"""Run a UVM 1.2 object snapshot exercise with its paired negative control."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit import ROOT, CMDS, audit, check, header, load_cases, summary

BUILD = ROOT / ".build"


def tool_output(command, work):
    tool, *args = command
    binary = shutil.which(tool)
    if not binary:
        raise RuntimeError(f"Missing {tool}. Add the Vivado bin directory to PATH.")
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    status = subprocess.run([binary, *args], stdin=subprocess.DEVNULL, cwd=work, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    text = status.stdout.decode("utf-8", errors="backslashreplace").replace("\r", "")
    return status.returncode, "\n$ " + " ".join(command) + "\n" + text + "\n"


def simulate(case, record=False):
    name = case["id"]
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=name + "-", dir=BUILD) as folder:
        work = Path(folder)
        source = (ROOT / case["file"]).read_bytes()
        (work / "exercise.sv").write_bytes(source)
        common = ""
        for command in CMDS[:2]:
            code, text = tool_output(command, work)
            common += text
            if code:
                failure = BUILD / (name + ".build.log")
                failure.write_text(common, encoding="utf-8")
                raise RuntimeError(f"{command[0]} failed, see {failure}")

        # Only the runtime plusarg differs. Both runs share the same snapshot.
        archives = []
        for fault in (False, True):
            command = CMDS[2 + int(fault)]
            code, text = tool_output(command, work)
            log = header(case, source, fault) + common + text
            filename = name + ("-fault.log" if fault else ".log")
            temp = work / filename
            temp.write_bytes(log.encode("utf-8"))
            try:
                if code:
                    raise RuntimeError(f"xsim exited {code}, see {BUILD / filename}")
                check(case, log, fault)
                if record:
                    archives.append((filename, log))
            finally:
                temp.replace(BUILD / filename)

        # Never publish the normal trace until its negative control passed too.
        if record:
            (ROOT / "logs").mkdir(exist_ok=True)
            for filename, log in archives:
                temp = work / filename
                temp.write_bytes(log.encode("utf-8"))
                temp.replace(ROOT / "logs" / filename)


def main():
    cases = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=["all", *[c["id"] for c in cases]])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", action="store_true", help="Replace the verified log pair")
    mode.add_argument("--audit", action="store_true", help="Check existing logs without XSim")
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
