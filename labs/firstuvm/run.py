"""Run the fixed UVM classroom variants. No input HDL or arbitrary simulator flags."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from audit import ROOT, COMMANDS, IDS, SOURCE, args_for, audit, check, digest, header, load_manifest, sources, summary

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
    log = "$ " + " ".join(command) + "\n" + text.rstrip() + f"\nEXIT {process.returncode}\n"
    if process.returncode != 0:
        (BUILD/"failed.log").write_bytes(log.encode("utf8"))
        raise RuntimeError(f"{command[0]} failed. See {BUILD/'failed.log'}")
    return log


def display(name,log):
    rows=check(name,log)
    for row in rows:
        print(row)
    for report in re.findall(r"^UVM_ERROR classroom\.sv.*$",log,re.M):
        print(report)
    print(summary(name),flush=True)


def simulate(names,record):
    load_manifest()
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="class-",dir=BUILD) as directory:
        work=Path(directory)
        for filename,data in sources().items():
            (work/filename).write_bytes(data)
        common=header()+"".join(launch(command,work) for command in COMMANDS[:2])
        saved={}
        for name in names:
            args=args_for(name)
            (work/"test.args").write_bytes(args.encode("ascii"))
            text=common+"test.args\n"+args+launch(COMMANDS[2],work)
            path=f"logs/{name}.log"
            temporary=work/f"{name}.log"
            temporary.write_bytes(text.encode())
            temporary.replace(BUILD/temporary.name)
            display(name,text)
            saved[path]=text.encode()
        if record:
            if tuple(names)!=IDS:
                raise ValueError("Record all four variants together")
            receipts={p:digest((ROOT/p).read_bytes()) for p in (SOURCE,"manifest.json")}
            receipts.update({p:digest(data) for p,data in saved.items()})
            saved["evidence.json"]=(json.dumps(receipts,indent=2)+"\n").encode()
            (ROOT/"logs").mkdir(exist_ok=True)
            for path,data in saved.items():
                tmp=work/Path(path).name
                tmp.write_bytes(data)
                tmp.replace(ROOT/path)
            audit()


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("mode",choices=("all",*IDS))
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--audit",action="store_true")
    group.add_argument("--record",action="store_true")
    args=parser.parse_args()
    if args.record and args.mode!="all":
        parser.error("Use all --record to archive the same build.")
    names=IDS if args.mode=="all" else (args.mode,)
    if args.audit:
        audit(names)
        for name in names:
            display(name,(ROOT/f"logs/{name}.log").read_text(encoding="utf8"))
    else:
        simulate(names,args.record)


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
        sys.exit(f"ERROR firstuvm {exc}")
