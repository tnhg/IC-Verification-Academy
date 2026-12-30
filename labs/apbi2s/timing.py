"""Compare native output to a read-only observation and a format-only variation."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from setup_tools import ROOT,SIM,META,stage,icarus,check

def compare(raw):
    observed=re.findall(r"(?m)^OBS (?:read|error)_ns=(\d+) real_ns=(\d+)\.0 fmt_t=(\d+)$",raw)
    check(observed==[("1000","1000","10000"),("1000","1000","1000"),
                     ("78376","78376","783760"),("78376","78376","78376")],"Clock scale observation")
    check(raw.count("SIMULATION PASSED")==6 and raw.count("SIMULATION FAILED")==3,"Unexpected status")
    check(raw.count("EXIT 0\n")==15,"Unexpected exit")
    check("ERROR: TX_UNDER set again after the racing clear 78376 ns" in raw,"Formatted negative")
    check(raw.count("783760 ns")==2,"Unformatted negative")
    return "PASS apbi2s time | APB=1000 ns | injected error=78376 ns | native %t unit=100ps | same outcomes"

def capture():
    (ROOT/".runs").mkdir(exist_ok=True)
    path=ROOT/".runs/timing.log"
    with path.open("w",encoding="utf8") as log:
        print(META["repo"],META["commit"],file=log)
        for test,fault in (("reset_values",False),("tx_underrun",False),("tx_underrun",True)):
            with tempfile.TemporaryDirectory(dir="/tmp",prefix="stamp-") as temp:
                work=Path(temp)
                stage(work,fault)
                env=icarus(work)
                cwd=work/SIM
                (cwd/"stamp.sv").write_bytes((ROOT/"stamp.sv").read_bytes())
                def command(args):
                    print("$"," ".join(args),file=log)
                    proc=subprocess.run(args,cwd=cwd,env=env,timeout=60,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
                    raw=proc.stdout.replace(str(work)+"/","")
                    log.write(raw)
                    print("EXIT",proc.returncode,file=log,flush=True)
                    proc.check_returncode()
                    return raw
                print("CASE",test,"fault",int(fault),file=log)
                native=command(["./run",test,"-seed","71","-nodump"]).split("Start Verilog simulation...\n")[1]
                for formatting in (False,True):
                    extra=["-DFORMAT_NS"] if formatting else []
                    check(command(["iverilog","-o","stamp.vvp","-c","submit_sim.f","-DSEED=71","-DNODUMP",*extra,"stamp.sv"])=="","unexpected compile message")
                    actual=command(["vvp","-N","stamp.vvp"])
                    cleaned=re.sub(r"(?m)^OBS .*\n","",actual)
                    if formatting:
                        native_formatted=re.sub(r" +(\d+) ns\n",lambda m:" "+str(int(m[1])//10)+" ns\n",native)
                        check(cleaned==native_formatted,"Formatting changed more than the time suffix")
                    else:check(cleaned==native,"Observer changed the run")
    print(compare(path.read_text("utf8")))

if __name__=="__main__":
    if os.name=="nt":
        sys.exit(subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s","timing.py"],cwd=ROOT))
    capture()
