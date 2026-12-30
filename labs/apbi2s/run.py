"""Run two upstream tests and one pin-only teaching probe in isolated copies."""
import argparse
from datetime import datetime,timezone
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from setup_tools import ROOT,META,IV,VVP,RTL,VENDOR,SIM,stage,icarus,mutation,rtl,check

def capture(work,log,fault):
    stage(work,fault)
    env=icarus(work)
    print(META["repo"]+" @ "+META["commit"],datetime.now(timezone.utc).isoformat(),IV,VVP,sep="\n",file=log)
    if fault:print(mutation((VENDOR/RTL).read_bytes())[1],file=log)
    def run(folder,args,status=0):
        print("$ cd",folder.relative_to(work).as_posix(),"&&"," ".join(args),file=log,flush=True)
        proc=subprocess.Popen(args,cwd=folder,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              start_new_session=True)
        try:
            raw=proc.communicate(timeout=60)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            log.write(proc.communicate()[0].decode("utf8","replace").replace(str(work)+"/",""))
            raise
        log.write(raw.decode("utf8").replace(str(work)+"/",""))
        print("EXIT",proc.returncode,file=log,flush=True)
        check(proc.returncode==status,"Unexpected exit for "+args[0])
    for test in ("tx_formats","tx_underrun"):
        run(work/SIM,["./run",test,"-seed","71","-nodump"])
    run(work,["iverilog","-g2012","-s","apbi2s_probe","-o","probe.vvp",*rtl(),"probe.sv"])
    run(work,["vvp","-N","probe.vvp"],int(fault))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",choices=["apbi2s"])
    p.add_argument("--fault",action="store_true")
    args=p.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    path=runs/("apbi2s.fault.log" if args.fault else "apbi2s.log")
    try:
        with tempfile.TemporaryDirectory(prefix="apbi2s-",dir="/tmp") as temp:
            with path.open("w",encoding="utf8") as log:
                capture(Path(temp),log,args.fault)
            from checks import validate
            verdict=validate(path.read_text("utf8"),args.fault)
        with path.open("a",encoding="utf8") as log:print(verdict,file=log)
        print(verdict)
        return 0
    except Exception as error:
        print("FAIL apbi2s",error)
        return 1

if __name__=="__main__":
    sys.exit(main())
