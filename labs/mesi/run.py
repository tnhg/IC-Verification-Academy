"""Check all MESI proof jobs and every reachable input transition, or replay one mutation."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

import formal
from runtime import ROOT,stage
from checks import META,COMPILE,check,sources,vectors,vector_step,summary,validate
from oracle import activation


def execute(cwd,env,log,command,rc=0):
    child=subprocess.Popen(command.split(),cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        child.wait(timeout=150)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid,signal.SIGKILL)
        child.wait()
        raise
    print("EXIT",child.returncode,file=log,flush=True)
    check(child.returncode==rc,"Unexpected return code "+command)


def populate(dest,files,extra=False,mutate=False):
    for name,raw in files.items():
        if mutate and name=="rtl/mesi_cache_core.v":
            after=formal.MUTANT.encode()
            before=after.replace(b": ST_M;",b": ST_S;")
            check(raw.count(before)==1,"Mutation point")
            raw=raw.replace(before,after)
        if extra and name=="rtl/mesi_multi_cache.v":
            check(raw.count(b"endmodule")==1,"Coverage insertion point")
            raw=raw.replace(b"endmodule",activation().encode()+b"endmodule")
        path=dest/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(raw)


def collect(work,runs,log,fault):
    files=sources()
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),sep="\n",file=log,flush=True)
    env=stage(work,log)
    if fault:
        print("MUTATION rtl/mesi_cache_core.v "+formal.MUTANT,file=log,flush=True)
    project=work/"upstream"
    populate(project,files,mutate=fault)
    if not fault:
        populate(work/"checks",files,extra=True)
    tag="formal.fault" if fault else "formal"
    with (runs/(tag+".log")).open("w",encoding="utf8") as report:
        for job in formal.jobs(fault):
            command="sby -f "+formal.config(job)+".sby"
            print(f"$ [{job}] {command}",file=report,flush=True)
            execute(formal.taskdir(work,job),env,report,command,2 if fault else 0)
    formal.archive(work,runs/(tag+".zip"),fault)
    details,sample=formal.inspect(runs,fault,files)
    (runs/("counterexample.vcd" if fault else "ownership.vcd")).write_bytes(sample.encode("utf8"))
    print("BEGIN CHECKS",file=log)
    print(*summary(runs,fault,details,sample),sep="\n",file=log)
    (project/"probe.sv").write_bytes((ROOT/"probe.sv").read_bytes())
    print("$ "+COMPILE,file=log,flush=True)
    execute(project,env,log,COMPILE)
    for name,data,flags in vectors(fault):
        (project/"vectors.txt").write_bytes(data.encode("ascii"))
        info,cmd=vector_step(name,data,flags)
        print(info,cmd,sep="\n",file=log,flush=True)
        execute(project,env,log,cmd[2:],int(fault))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["mesi"])
    parser.add_argument("--fault",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/("mesi.fault.log" if args.fault else "mesi.log")
    try:
        with tempfile.TemporaryDirectory(prefix="mesi-",dir="/tmp") as folder:
            with path.open("w",encoding="utf8") as log:
                collect(Path(folder),runs,log,args.fault)
        result=validate(runs,path.read_text("utf8"),args.fault)
        with path.open("a",encoding="utf8") as log:
            print(result,file=log)
        print(result)
        return 0
    except Exception as exc:
        print("FAIL mesi",str(exc),path,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
