"""Run two upstream tests and one read-side-effect probe without touching vendor files."""
from setup_tools import ROOT,IV,VVP,ORIGIN,RTL,MUT_SHA,MUTANT,shell,stage,check
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile


def capture(work,log,fault):
    repo=stage(work,fault)
    (repo/"probe.sv").write_bytes((ROOT/"probe.sv").read_bytes())
    env=shell(work)
    print(ORIGIN,IV,VVP,sep="\n",file=log)
    if fault:print("MUTANT",MUTANT,"rtl/sram_ctrl.sv:23",MUT_SHA,file=log)

    def call(args,want=0):
        print("$"," ".join(args),file=log,flush=True)
        p=subprocess.run(args,cwd=repo,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=40)
        print(p.stdout.decode("utf8").rstrip(),file=log)
        print("EXIT",p.returncode,file=log,flush=True)
        check(p.returncode==want,"Unexpected tool result for "+args[0])

    for stem,test in [("apb_tb","tb/apb_tb.sv"),("apb_rand_tb","tb/apb_rand_tb.sv"),("probe","probe.sv")]:
        program="sim/"+stem+".vvp"
        call(["iverilog","-g2012","-o",program,*RTL,test])
        params=["+seed=1","+n=3000"] if stem=="apb_rand_tb" else []
        call(["vvp",program,*params],int(fault and stem=="probe"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project",choices=["apbsram"])
    parser.add_argument("--fault",action="store_true")
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    path=ROOT/".runs"/("apbsram.fault.log" if args.fault else "apbsram.log")
    path.parent.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=path.parent,prefix="short-") as scratch:
            with path.open("w",encoding="utf8") as log:capture(Path(scratch),log,args.fault)
        from checks import validate
        verdict=validate(path.read_text("utf8"),args.fault)
        with path.open("a",encoding="utf8") as log:print(verdict,file=log)
        print(verdict)
        return 0
    except Exception as e:
        print("FAIL apbsram",e)
        return 1


if __name__=="__main__":
    sys.exit(main())
