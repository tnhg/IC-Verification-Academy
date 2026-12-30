"""Exercise the original SPI irq_pkg and one reversible boundary mutation on XSim 2023.2."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from audit import BASE, COMMANDS, UVM, audit, check, header, materials, sha, status, verify_basic

BUILD = BASE/".build"


def launch(command, work):
    binary = shutil.which(command[0])
    if not binary:
        raise RuntimeError(f"Add Vivado bin to PATH. Missing {command[0]}.")
    env = os.environ.copy()
    env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    process = subprocess.run([binary, *command[1:]], cwd=work, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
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


def simulate(fault):
    files = materials(fault)
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD,prefix="irq-") as tmp:
        work = Path(tmp)
        for name, data in files.items():
            (work/name).parent.mkdir(exist_ok=True,parents=True)
            (work/name).write_bytes(data)
        body = header(fault,files) + "".join(launch(c,work) for c in COMMANDS)
        (BUILD/("fault.log" if fault else "normal.log")).write_bytes(body.encode("utf8"))
        check(fault,body)
        return body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--audit",action="store_true")
    flags.add_argument("--record",action="store_true")
    args = parser.parse_args()
    if args.audit:
        audit()
    else:
        verify_basic((UVM/"logs/spi.log").read_text(encoding="utf8"))
        logs = {"logs/"+name+".log": simulate(bool(i)) for i,name in enumerate(("normal","fault"))}
        if args.record:
            (BASE/"logs").mkdir(exist_ok=True)
            for path,body in logs.items():
                (BASE/path).write_bytes(body.encode("utf8"))
            pins = {name:sha((BASE/name).read_bytes()) for name in (*logs,"probe.sv")}
            (BASE/"evidence.json").write_bytes((json.dumps(pins,indent=2)+"\n").encode("ascii"))
    print(status())


if __name__=="__main__":
    main()
