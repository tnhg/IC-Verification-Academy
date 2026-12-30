"""Rebuild the pinned SECDED example in an isolated directory, optionally omitting one status flag."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from checks import (ROOT,RTL,META,IV,VVP,SYNTH,BUILD,packages,mutation,sources,synthesis,validate)
from model import check,sweep


def prepare(work,log,fault):
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),sep="\n",file=log)
    labs=packages()[0]
    tools=work/"bin"
    tools.mkdir()
    iv=labs/"newrtl/.runtime/icarus"
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",LANG="C.UTF-8",IV_HOME=str(iv))
    for tool,opt,version in (("iverilog","-B",IV),("vvp","-M",VVP)):
        check((iv/"bin"/tool).is_file(),"Prepare Icarus with labs/newrtl/setup.sh")
        exe=tools/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV_HOME/lib"\nexec "$IV_HOME/bin/{tool}" {opt} "$IV_HOME/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        out=subprocess.check_output([tool,"-V"],cwd=work,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        check(out.splitlines()[0]==version and "Unable to" not in out,"Unexpected "+tool+" version")
        print(version,file=log)
    files=sources()
    if fault:
        files[RTL],note=mutation(files[RTL])
        print(note,file=log)
    else:
        sys.path.insert(0,str(labs/"apbtimer"))
        from extras import extract
        extract(work,env,log)
    for path,data in files.items():
        dest=work/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
    for probe in ("sweep.sv","timeline.sv"):
        (work/probe).write_bytes((ROOT/probe).read_bytes())
    return env


def capture(work,outdir,log,fault):
    env=prepare(work,log,fault)

    def run(cmd,code=0):
        print("$ "+cmd,file=log,flush=True)
        child=subprocess.Popen(cmd.split(),cwd=work,env=env,stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,start_new_session=True)
        try:
            data=child.communicate(timeout=150)[0]
        except subprocess.TimeoutExpired:
            os.killpg(child.pid,signal.SIGKILL)
            log.write(child.communicate()[0].decode("utf8","replace"))
            raise
        if cmd=="make synth" and child.returncode==0:
            report=(work/"build/synthesis.log").read_bytes()
            (outdir/"synthesis.log").write_bytes(report)
            if data!=SYNTH.encode()+report:
                log.write(data.decode("utf8","replace"))
                raise ValueError("Build output inconsistent with synthesis.log")
            print(SYNTH+"REPORT synthesis.log",file=log)
        else:
            log.write(data.decode("utf8"))
        print("EXIT",child.returncode,file=log,flush=True)
        check(child.returncode==code,"Unexpected exit for "+cmd)

    run("make test",2 if fault else 0)
    if not fault:
        run("yosys -V")
        run("make synth")
        print(synthesis((outdir/"synthesis.log").read_bytes()),file=log)
        run(BUILD.format("sweep"))
        run("vvp -N sweep.vvp")
        raw=(work/"sweep.log").read_bytes()
        (outdir/"sweep.log").write_bytes(raw)
        print(sweep(raw),file=log)
    run(BUILD.format("timeline"))
    run("vvp -N timeline.vvp",int(fault))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["secded"])
    parser.add_argument("--fault",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/("secded.fault.log" if args.fault else "secded.log")
    try:
        with tempfile.TemporaryDirectory(prefix="v24sec-",dir="/tmp") as temp:
            work=Path(temp)
            outdir=work/"evidence"
            outdir.mkdir()
            try:
                with path.open("w",encoding="utf8") as log:
                    capture(work,outdir,log,args.fault)
                verdict=validate(outdir,path.read_text("utf8"),args.fault)
            finally:
                for artifact in outdir.iterdir():
                    (runs/artifact.name).write_bytes(artifact.read_bytes())
        with path.open("a",encoding="utf8") as log:
            print(verdict,file=log)
        print(verdict)
        return 0
    except Exception as exc:
        print("FAIL secded",exc,path,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
