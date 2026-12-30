"""Credit bridge simulation. --full includes every upstream UVM and mutation target."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from suite import ROOT, META, PROBE, prepare, upstream, execute, pack, check, sha
from oracle import CONFIGS, sweep, timeline


def probes(project, env, log, fault):
    shutil.copyfile(ROOT/"probe.sv", project/"probe.sv")
    dest = project/"rtl/credit_bridge.sv"
    if fault:
        old = b"if (output_fire) begin"
        new = b"if (output_fire && !(input_fire && fifo_count == FIFO_DEPTH_COUNT)) begin"
        original = dest.read_bytes()
        check(original.count(old)==1,"mutation location")
        dest.write_bytes(original.replace(old,new))
        print("MUTATION hold read pointer on full swap sha256="+sha(dest.read_bytes()),file=log)

    def command(args, code=0):
        print("$ "+" ".join(args),file=log,flush=True)
        path = project/"step.log"
        try:
            execute(args,project,env,180,path,code)
        finally:
            log.write(path.read_text("utf-8"))
        print("EXIT",code,file=log,flush=True)

    command(PROBE)
    if not fault:
        for profile in range(len(CONFIGS)):
            plan = sweep(profile)
            raw = "".join(plan.rows).encode("ascii")
            (project/"vectors.txt").write_bytes(raw)
            print("ORACLE",plan.summary(),sha(raw),file=log)
            command(["./obj_dir/Vprobe",f"+profile={profile}",f"+length={len(plan.rows)}"])
    plan = timeline()
    raw = "".join(plan.rows).encode("ascii")
    (project/"vectors.txt").write_bytes(raw)
    print("TIMELINE",plan.summary(),sha(raw),file=log)
    command(["./obj_dir/Vprobe","+profile=0","+length=20","+trace"],int(fault))


def collect(runs, log, fault):
    with tempfile.TemporaryDirectory(prefix="credit-",dir="/tmp") as d:
        env,project = prepare(Path(d),log)
        if not fault:
            results = upstream(project,env,log,False)
            pack(results,runs/"directed.zip")
            for name in ["test","regression"]:
                lines = (results/"console"/(name+".log")).read_text("utf-8").splitlines()
                for line in lines:
                    if line.startswith(("[RUN ]","[PASS]","SUMMARY:")):
                        print(line,file=log)
        probes(project,env,log,fault)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["credit"])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fault",action="store_true")
    group.add_argument("--full",action="store_true")
    args = parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs = ROOT/".runs"
    runs.mkdir(exist_ok=True)
    target = runs/("credit.fault.log" if args.fault else "credit.full.log" if args.full else "credit.log")
    with target.open("w",encoding="utf-8") as log:
        try:
            if args.full:
                from full import collect as collect_full
                collect_full()
                from review import full_verdict
                verdict = full_verdict(runs,log)
            else:
                collect(runs,log,args.fault)
                log.flush()
                from checks import verify
                verdict = verify(runs,target.read_text("utf-8"),args.fault)
        except Exception as exc:
            verdict = "FAIL credit | "+repr(exc)
        print(verdict,file=log)
    print(verdict)
    return int(verdict.startswith("FAIL"))


if __name__=="__main__":
    sys.exit(main())
