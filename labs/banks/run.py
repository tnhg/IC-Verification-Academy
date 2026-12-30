"""Run smoke, reproduce one trapped defect, or replay all 1520 matrix jobs and their companion checks."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tarfile
import tempfile

from runtime import ROOT, stage, formal
from contract import (META, COMMANDS, DISPLAY, FAULT, REGRESS, MUTATE, COVER, FORMAL, check, sha, sources, compile_cmd)


def execute(cwd,env,log,cmd,code=0):
    timeout={REGRESS:9600,MUTATE:1800,COVER:1200,FORMAL:2800}.get(cmd,540)
    print("$ "+cmd,file=log,flush=True)
    proc=subprocess.Popen(cmd.split(),cwd=cwd,env=env,stderr=subprocess.STDOUT,stdout=log,start_new_session=True)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.wait()
        raise
    print("EXIT",proc.returncode,file=log,flush=True)
    check(proc.returncode==code,"Unexpected exit for "+cmd)


def preserve(src,runs,name,log):
    # Evidence is plain text plus coverage and waveform files. Never archive executables.
    files={}
    for p in src.rglob("*"):
        rel=p.relative_to(src).as_posix()
        if p.is_file() and (rel.startswith("results/") or rel in ("synth/results.md","docs/conflict_study.md","docs/img/conflict_study.png") or
            rel.startswith("sim_build/") and p.name=="build.log" or
            rel.startswith("formal/") and p.name in ("logfile.txt","status","config.sby") or
            rel.startswith("formal/") and p.suffix in (".vcd",".xml")):
            files[rel]=p
    dest=runs/(name+".tar.xz")
    with tarfile.open(dest,"w:xz",preset=3) as bundle:
        for rel in sorted(files):
            bundle.add(files[rel],arcname=rel,recursive=False)
    print("EVIDENCE",dest.name,"files="+str(len(files)),"sha256="+sha(dest.read_bytes()),file=log,flush=True)
    for target,rel in DISPLAY[name].items():
        if rel in files:
            (runs/target).write_bytes(files[rel].read_bytes())


def collect(work,runs,log,name):
    orig=sources()
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),sep="\n",file=log)
    env=stage(work,log,name=="banks.full")
    src=work/"banks"
    for rel,data in orig.items():
        # Never use the repository's old result files as evidence.
        if rel.startswith("results/") or rel in ("synth/results.md","docs/conflict_study.md","docs/img/conflict_study.png"):
            continue
        path=src/rel
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(data)
        if path.suffix==".sh":
            path.chmod(0o755)
    engines={}
    if name=="banks.full":
        prove,synth=formal(work,env,log)
        engines={"z3 --version":prove,"yosys-abc -c version":prove,FORMAL:prove,"yosys -V":synth,"make synth":synth}
    print("BEGIN CHECKS",file=log)
    try:
        for cmd in COMMANDS[name]:
            execute(src,engines.get(cmd,env),log,cmd,int(cmd==FAULT))
    finally:
        preserve(src,runs,name,log)
    if name!="banks.full":
        from oracle import make_vectors
        fault=name=="banks.fault"
        (src/"probe.sv").write_bytes((ROOT/"probe.sv").read_bytes())
        raw=make_vectors().encode("ascii")
        (src/"vectors.txt").write_bytes(raw)
        print("VECTORS",len(raw.splitlines()),"sha256="+sha(raw),file=log,flush=True)
        execute(src,env,log,compile_cmd(fault))
        execute(src,env,log,"./obj_dir/Vprobe",int(fault))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["banks"])
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--fault",action="store_true")
    mode.add_argument("--full",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    name="banks.fault" if args.fault else "banks.full" if args.full else "banks"
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/(name+".log")
    try:
        with tempfile.TemporaryDirectory(prefix="banks-",dir="/tmp") as folder:
            work=Path(folder)
            out=work/"evidence"
            out.mkdir()
            try:
                with path.open("w",encoding="utf8") as log:
                    collect(work,out,log,name)
                from checks import validate
                verdict=validate(out,path.read_text("utf8"),name)
            finally:
                for file in out.iterdir():
                    (runs/file.name).write_bytes(file.read_bytes())
        with path.open("a",encoding="utf8") as log:
            print(verdict,file=log)
        print(verdict)
        return 0
    except Exception as error:
        print("FAIL",name,error,path,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
