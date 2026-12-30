"""Rebuild and verify the direct-subscriber matrix with the installed XSim UVM 1.2 library."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from audit import BASE,ID,CMDS,ORDER,cmd,header,audit

def run(work,argv):
    exe=shutil.which(argv[0])
    if not exe:
        raise RuntimeError("Add Vivado bin to PATH (missing "+argv[0]+")")
    env=os.environ.copy()
    env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
    p=subprocess.run([exe,*argv[1:]],cwd=work,env=env,stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    s=p.stdout.decode("utf8","backslashreplace").replace("\r","")
    for prefix in (work.as_posix(),str(work)):
        s=s.replace(prefix+"/","").replace(prefix+"\\","")
    s=re.sub(r"(?m)^(UVM_\w+) \S*:.*?[/\\]xlnx_uvm_package\.sv\(",r"\1 <uvm>/xlnx_uvm_package.sv(",s)
    s=re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]xlnx_uvm_package\.sv',"<uvm>/xlnx_uvm_package.sv",s)
    s=re.sub(r"(?m)^Running: .+?[/\\]xelab\.exe ","Running: xelab ",s)
    s=re.sub(r"(?m)[ \t]+$","",s)
    result="$ "+" ".join(argv)+"\n"+s.rstrip()+f"\nEXIT {p.returncode}\n"
    if p.returncode:
        (BASE/".runs/failed.log").write_bytes(result.encode())
        raise RuntimeError(argv[0]+" failed. See .runs/failed.log")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",nargs="?",default=ID,choices=[ID])
    parser.parse_args()
    folder=BASE/".runs"
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fanout-",dir=folder) as tmp:
        work=Path(tmp)
        (work/"fanout.sv").write_bytes((BASE/"fanout.sv").read_bytes())
        start=header()+"".join(run(work,command) for command in CMDS)
        for fault,name in enumerate(("normal","fault")):
            with (folder/(name+".log")).open("w",encoding="utf-8",newline="\n") as log:
                log.write(start)
                for named,wired in ORDER:
                    print("RUN",name,named,wired,flush=True)
                    log.write(run(work,cmd(named,wired,fault)))
                    log.flush()
        audit(folder)
    print("PASS",ID,"4 normal and 4 detected, 16 publications and 32 callbacks; logs in .runs")


if __name__=="__main__":
    main()
