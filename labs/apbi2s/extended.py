"""Optional full native regression, parameter sweep, Verilator lint, or code coverage."""
import argparse
from datetime import datetime,timezone
import importlib.util
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from setup_tools import ROOT,META,IV,VVP,SIM,stage,icarus,labs,check
import matrix

TARGETS={"regression":["./run_all"],"sweep":["./run_all","-sweep"],"lint":["./run_lint"],
         "lint-sweep":["./run_lint","-sweep"],"coverage":["./run_all","-cov"]}

def prepare(work,kind,log):
    stage(work)
    if kind in ("regression","sweep"):
        env=icarus(work)
        private=labs()/"newrtl/.runtime/python/bin"
        if (private/"python3").exists():
            env["PATH"]=str(private)+":"+env["PATH"]
        print(IV,VVP,sep="\n",file=log)
    else:
        path=labs()/"credit/runtime.py"
        spec=importlib.util.spec_from_file_location("vl052",path)
        lib=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lib)
        env=lib.stage(work,log)
        env.update(COV_JOBS="6",COV_TIMEOUT="200",COV_ARCHIVE="0",TERM="dumb",
                   PYTHONNOUSERSITE="1",PYTHONUNBUFFERED="1",PYTHONHASHSEED="0")
        check(shutil.disk_usage(work).free>4*2**30,"At least 4 GiB free required for this local configuration")
        for cmd in (["verilator","--version"],["g++","--version"]):
            line=subprocess.check_output(cmd,env=env,cwd=work,timeout=15,text=True).splitlines()[0]
            print(line,file=log)
            if cmd[0]=="verilator":check(line==lib.VERSION,"Expected the credit Verilator cache")
    print(subprocess.check_output(["python3","--version"],env=env,cwd=work,timeout=15,text=True).strip(),file=log)
    return env

def run(kind,destination):
    with tempfile.TemporaryDirectory(dir="/tmp",prefix="apbi2s-ext-") as tmp:
        work=Path(tmp)
        command=TARGETS[kind]
        cwd=work/SIM
        with (work/"main.log").open("w") as log:
            print("repo",META["repo"],META["commit"],datetime.now(timezone.utc).isoformat(),file=log)
            env=prepare(work,kind,log)
            print("$ cd",SIM,"&&"," ".join(command),file=log,flush=True)
            start=time.monotonic()
            proc=subprocess.Popen(command,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                rc=proc.wait(timeout=10800)
            except (subprocess.TimeoutExpired,KeyboardInterrupt):
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
                raise
            print("EXIT",rc,"TIME",round(time.monotonic()-start,3),file=log)
        def clean(path):return path.read_text(encoding="utf8").replace(tmp+"/","<WORK>/")
        (destination/(kind+".log")).write_text(clean(work/"main.log"),encoding="utf8")
        if kind=="sweep":
            with (destination/"sweep-pairs.log").open("w") as log:
                for f in sorted((cwd/"log_sweep").glob("*/*.log")):
                    log.write("@@ LOG "+f.parent.name+" "+f.stem+"\n"+clean(f))
        if kind=="coverage":
            with (work/"waiver.log").open("w") as log:
                cmd=["python3","../bin/cov_report.py","cov/dats","--lint"]
                print("$"," ".join(cmd),file=log,flush=True)
                extra=subprocess.run(cmd,env=env,cwd=cwd,stdout=log,stderr=subprocess.STDOUT,timeout=240)
                print("EXIT",extra.returncode,file=log)
            (destination/"waiver-lint.log").write_text(clean(work/"waiver.log"),encoding="utf8")
            check((cwd/"cov/coverage.html").stat().st_size>0,"Missing upstream HTML output")
            check(len(list((cwd/"cov/dats").glob("*.dat")))>=301,"Missing code coverage data")
        check(rc==0,"Upstream target returned "+str(rc))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite",choices=["regression","sweep","lint","coverage"])
    opt=p.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "extended.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    destination=ROOT/".runs"
    destination.mkdir(exist_ok=True)
    run(opt.suite,destination)
    if opt.suite=="lint":
        run("lint-sweep",destination)
        verdict=matrix.lint(destination)
    elif opt.suite=="coverage":verdict=matrix.coverage(destination)
    else:verdict=matrix.functionals(destination,opt.suite=="sweep")
    print("PASS apbi2s",verdict)
    return 0

if __name__=="__main__":
    sys.exit(main())
