"""Replay the IRQ_EN bit-bash experiment with XSim's precompiled UVM 1.2."""
from pathlib import Path
import subprocess
import re
import shutil
import argparse
import tempfile
import os

from checks import CACHE,CASES,CMD,source,build_cmds,validate

def launch(command, work):
    binary=shutil.which(command[0])
    if not binary:raise RuntimeError("Vivado bin missing from PATH")
    env=os.environ.copy()
    env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
    proc=subprocess.run([binary,*command[1:]],cwd=work,env=env,stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=200)
    text=proc.stdout.decode("utf8","backslashreplace").replace("\r","")
    for p in (str(work),work.as_posix()):text=text.replace(p+"/","").replace(p+"\\","")
    text=re.sub(r"(?m)^(UVM_\w+) \S*:.*?[/\\]xlnx_uvm_package\.sv\(",r"\1 <uvm>/xlnx_uvm_package.sv(",text)
    text=re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]xlnx_uvm_package\.sv',"<uvm>/xlnx_uvm_package.sv",text)
    text=re.sub(r"(?m)^Running: .+?[/\\]xelab\.exe ","Running: xelab ",text)
    out="$ "+" ".join(command)+"\n"+text.rstrip()+f"\nEXIT {proc.returncode}\n"
    if proc.returncode!=0:
        (CACHE/"failed.log").write_bytes(out.encode())
        raise RuntimeError(command[0]+" failed: "+text[-720:])
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["all",*CASES])
    opt=p.parse_args()
    CACHE.mkdir(exist_ok=True)
    for mutant in (False,True):
        selected=[k for k,v in CASES.items() if mutant==v and opt.mode in ("all",k)]
        if not selected:continue
        with tempfile.TemporaryDirectory(prefix="bb-",dir=CACHE) as folder:
            work=Path(folder)
            files,header=source(mutant)
            for name,raw in files.items():(work/name).write_bytes(raw)
            common=header+"".join(launch(cmd,work) for cmd in build_cmds(files))
            for mode in selected:
                args=f"-testplusarg CASE={mode}\n"
                (work/"case.args").write_bytes(args.encode())
                raw=common+"case.args\n"+args+launch(CMD,work)
                (CACHE/(mode+".log")).write_bytes(raw.encode())
                print(validate(mode,raw),flush=True)

if __name__=="__main__":
    main()
