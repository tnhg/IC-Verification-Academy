"""Replay the upstream frame test, its targeted negative control, or a separate language-mode comparison."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from contract import ROOT,META,TOP,IV,VVP,COMPILE,TEST,boot,sources,mutate,evidence,check,sha
from pixels import pack

IV_ROOT=ROOT.parent/"newrtl/.runtime/icarus"


def prepare(work,log):
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),sep="\n",file=log)
    tools=work/"bin"
    tools.mkdir()
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",LANG="C.UTF-8",IV_HOME=str(IV_ROOT))
    for tool,opt,version in (("iverilog","-B",IV),("vvp","-M",VVP)):
        check((IV_ROOT/"bin"/tool).is_file(),"Prepare Icarus with labs/newrtl/setup.sh")
        exe=tools/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV_HOME/lib"\nexec "$IV_HOME/bin/{tool}" {opt} "$IV_HOME/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        out=subprocess.check_output([tool,"-V"],cwd=work,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        check(out.splitlines()[0]==version and "Unable to" not in out,"Unexpected "+tool+" version")
        print(version,file=log)
    return env


def execute(work,env,log,cmd,code=0):
    print("$ "+cmd,file=log,flush=True)
    child=subprocess.Popen(cmd.split(),cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        child.wait(timeout=420 if cmd=="make test" else 210)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid,signal.SIGKILL)
        child.wait()
        raise
    print("EXIT",child.returncode,file=log,flush=True)
    check(child.returncode==code,"Unexpected exit for "+cmd)


def collect(work,output,log,name):
    files=sources()
    env=prepare(work,log)
    fault=name=="vga.fault"
    if fault:
        files[TOP]=mutate(files[TOP])
        print("MUTANT REMOVE_VSYNC_GATE "+sha(files[TOP]),file=log)
    for rel,raw in files.items():
        path=work/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw)
    if name=="language":
        (work/"startup.v").write_bytes((ROOT/"startup.v").read_bytes())
        for mode in ("2005","2012"):
            execute(work,env,log,boot(mode))
            execute(work,env,log,"vvp -N startup.vvp",int(mode=="2012"))
        return
    execute(work,env,log,"make test",2 if fault else 0)
    pack(work/"build",output/(name+".frames.zip"))
    print(*evidence(name,output,make=True),sep="\n",file=log)
    (work/"probe.v").write_bytes((ROOT/"probe.v").read_bytes())
    execute(work,env,log,COMPILE)
    execute(work,env,log,TEST,int(fault))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["vga"])
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--fault",action="store_true")
    mode.add_argument("--compare",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    name="language" if args.compare else "vga.fault" if args.fault else "vga"
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/(name+".log")
    try:
        with tempfile.TemporaryDirectory(prefix="vga-",dir="/tmp") as folder:
            work=Path(folder)
            output=work/"evidence"
            output.mkdir()
            try:
                with path.open("w",encoding="utf8") as log:
                    collect(work,output,log,name)
                from checks import validate
                verdict=validate(output,path.read_text("utf8"),name)
            finally:
                for file in output.iterdir():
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
