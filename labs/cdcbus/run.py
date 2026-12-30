"""Run all upstream CDC checks and independent probes, or reproduce EARLY_IDLE."""
import argparse
from datetime import datetime, timezone
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT, META, VERSION, IV, VVP, PROBE, GUARD, TIMELINE, REPLICAS, CONFIGS,
                    check, sha, sources, mutation, commands, upstream, validate)

LABS = ROOT.parent


def prepare(work, log, fault):
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),sep="\n",file=log)
    tools = work/"bin"
    if not fault:
        helper = LABS/"apbscore/runtime.py"
        check(sha(helper.read_bytes())=="f58b5afc6639b1a6fbb9c455b563ebf68a946a0fb0a33e8c079b65bb3b088047",
              "Unexpected simulator helper")
        spec = importlib.util.spec_from_file_location("apb_tools",helper)
        lib = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lib)
        env = lib.stage(work,log)
        env.update(MAKEFLAGS="OPT_FAST=-O0 OPT_GLOBAL=-O0 OPT_SLOW=-O0")
    else:
        tools.mkdir()
        env = dict(PATH=f"{tools}:/usr/bin:/bin",HOME=str(work),LANG="C.UTF-8",TMPDIR=str(work))
    env.update(PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1",PYTHONUNBUFFERED="1",
               IV_HOME=str(LABS/"newrtl/.runtime/icarus"),PY311=str(LABS/"newrtl/.runtime/python/bin/python3"))
    def install(name, line):
        tool = tools/name
        tool.write_text("#!/bin/sh\n"+line+"\n")
        tool.chmod(0o755)
    def version(name, flag, expected):
        report = subprocess.check_output([name,flag],cwd=work,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        check(report.splitlines()[0]==expected and "Unable to" not in report,"Unexpected version: "+name)
        print(expected,file=log)
    for tool,opt,expected in (("iverilog","-B",IV),("vvp","-M",VVP)):
        install(tool,f'export LD_LIBRARY_PATH="$IV_HOME/lib"\nexec "$IV_HOME/bin/{tool}" {opt} "$IV_HOME/lib/ivl" "$@"')
        version(tool,"-V",expected)
    if not fault:
        install("python3",'exec "$PY311" -B -s "$@"')
        version("python3","--version","Python 3.11.13")
        version("verilator","--version",VERSION)
        version("g++","--version","x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0")
    return env


def execute(cwd,env,log,cmd,code=0):
    print("$ "+cmd,file=log,flush=True)
    child=subprocess.Popen(cmd.split(),cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                           start_new_session=True)
    try:
        out,_=child.communicate(timeout=240 if cmd.startswith("make ") else 25)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid,signal.SIGKILL)
        child.wait()
        raise
    text=out.decode("utf8")
    log.write(text)
    print("EXIT",child.returncode,file=log,flush=True)
    check(child.returncode==code,"Unexpected return code: "+cmd)
    return text


def write_copy(dest,files):
    for name,raw in files.items():
        path=dest/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(raw)


def original(work,env,runs,files):
    # Fresh trees prevent make verilator from reusing the make test build.
    test=work/"test"
    fresh=work/"fresh"
    for path in (test,fresh):
        write_copy(path,files)
    path=runs/"upstream.log"
    with path.open("w",encoding="utf8") as log:
        summary=execute(test,env,log,"make test")
        execute(test,env,log,"make lint")
        execute(fresh,env,log,"make verilator")
        execute(fresh,env,log,"make icarus")
        for _,_,_,cmd in commands():
            for i in range(REPLICAS):
                execute(test if i%2==0 else fresh,env,log,cmd)
    raw=path.read_bytes()
    upstream(raw.decode("utf8"))
    return summary,sha(raw)


def collect(work,runs,log,fault):
    files=sources()
    env=prepare(work,log,fault)
    if fault:
        key="rtl/req_ack_sync.sv"
        files[key]=mutation(files[key])
        print("MUTATION EARLY_IDLE sha256="+sha(files[key]),file=log)
    else:
        summary,digest=original(work,env,runs,files)
        print("UPSTREAM sha256="+digest,file=log)
    print("BEGIN RUN",file=log)
    project=work/"probe"
    write_copy(project,files)
    for name in ("probe.sv","guard.sv"):
        (project/name).write_bytes((ROOT/name).read_bytes())
    if not fault:
        print("$ make test (summary)\n"+summary+"EXIT 0",file=log)
        execute(project,env,log,GUARD)
        execute(project,env,log,"vvp guard.vvp")
    execute(project,env,log,PROBE)
    if not fault:
        for s,d,p in CONFIGS:
            execute(project,env,log,f"vvp probe.vvp +sp={s} +dp={d} +phase={p} +words=256")
    execute(project,env,log,TIMELINE,int(fault))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["cdcbus"])
    parser.add_argument("--fault",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/("cdcbus.fault.log" if args.fault else "cdcbus.log")
    try:
        with tempfile.TemporaryDirectory(prefix="cdcbus-",dir="/tmp") as temp:
            with path.open("w",encoding="utf8") as log:
                collect(Path(temp),runs,log,args.fault)
        result=validate(runs,path.read_text("utf8"),args.fault)
        with path.open("a",encoding="utf8") as log:
            print(result,file=log)
        print(result)
        return 0
    except Exception as exc:
        print("FAIL cdcbus",str(exc),path,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
