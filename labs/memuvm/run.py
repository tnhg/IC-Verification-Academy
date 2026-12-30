"""Run all three upstream UVM seeds or detect one deliberate illegal reset write."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from runtime import ROOT,stage
from checks import (META, RTL, COMPILE, check, sha, seeds, names, sources, mutate, validate)


def execute(cwd,env,log,cmd,code=0):
    print("$ "+cmd,file=log,flush=True)
    proc=subprocess.Popen(cmd.split(),cwd=cwd,env=env,stderr=subprocess.STDOUT,stdout=log,start_new_session=True)
    try:
        proc.wait(timeout=360 if cmd.startswith("make run ") else 100)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.wait()
        raise
    print("EXIT",proc.returncode,file=log,flush=True)
    check(proc.returncode==code,"Unexpected exit for "+cmd)


def collect(work,runs,log,fault):
    files=sources()
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),sep="\n",file=log)
    env=stage(work,log)
    src=work/"p"
    for name,data in files.items():
        path=src/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(data)
    print("BEGIN CHECKS",file=log)
    execute(src,env,log,"make check")
    execute(src,env,log,"make export")
    check(all((src/key).read_bytes()==data for key,data in files.items()),"Upstream export changed source")
    print("EXPORT identical files=24",file=log)
    if fault:
        data=mutate(files[RTL])
        (src/RTL).write_bytes(data)
        print("MUTATION RESET_WRITE sha256="+sha(data),file=log)
    artifacts=names(fault)
    try:
        for seed in seeds(fault):
            execute(src,env,log,("make run" if seed==1 else "make seed")+f" SEED={seed}",2 if fault else 0)
    finally:
        for original,filename in artifacts.items():
            report=src/"results"/original
            if report.is_file():
                (runs/filename).write_bytes(report.read_bytes())
    for name in artifacts.values():
        print("EVIDENCE "+name+" sha256="+sha((runs/name).read_bytes()),file=log)
    (src/"probe.sv").write_bytes((ROOT/"probe.sv").read_bytes())
    execute(src,env,log,COMPILE)
    if not fault:
        execute(src,env,log,"vvp probe.vvp")
    execute(src,env,log,"vvp probe.vvp +trace",int(fault))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["memuvm"])
    parser.add_argument("--fault",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/("memuvm.fault.log" if args.fault else "memuvm.log")
    try:
        # Never accept stale build or seed outputs if the upstream command failed.
        with tempfile.TemporaryDirectory(prefix="memuvm-",dir="/tmp") as folder:
            work=Path(folder)
            output=work/"results"
            output.mkdir()
            try:
                with path.open("w",encoding="utf8") as log:
                    collect(work,output,log,args.fault)
                verdict=validate(output,path.read_text("utf8"),args.fault)
            finally:
                for file in output.glob("*.log"):
                    (runs/file.name).write_bytes(file.read_bytes())
        with path.open("a",encoding="utf8") as log:
            print(verdict,file=log)
        print(verdict)
        return 0
    except Exception as error:
        print("FAIL memuvm",error,path,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
