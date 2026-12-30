"""Replay every affected native APB read at its own archived seed, with an additional root."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from setup_tools import ROOT,META,stage,icarus,SIM,check
from units import rows,cmd

def worker(taskset,path):
    with tempfile.TemporaryDirectory(dir="/tmp",prefix="stamp-replay-") as temp:
        work=Path(temp)
        stage(work)
        env=icarus(work)
        env["OBSERVER"]=str(work/"format.sv")
        (work/"format.sv").write_bytes((ROOT/"format.sv").read_bytes())
        # Leave all project files and all original command-line arguments unchanged.
        # Include the observer only in the compiler invocation.
        wrapper=work/"bin/iverilog"
        wrapper.write_text('#!/bin/sh\nexec "$IVROOT/bin/iverilog" -B "$IVL" "$@" "$OBSERVER"\n')
        for i,row in taskset:
            args=cmd(row)
            result=subprocess.run(args,cwd=work/SIM,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True,timeout=300)
            block="@@ REPLAY "+row["suite"]+" "+" ".join(args)+"\n"
            block+=result.stdout.replace(str(work)+"/","<WORK>/")
            block+="EXIT "+str(result.returncode)+"\n"
            (path/(str(i)+".txt")).write_text(block)
            check(result.returncode==0 and "SIMULATION PASSED" in block and "CLOCK_CHECK" in block,
                  "Replay failed "+block[-550:])
            if i%10==0:print(i,"/",len(taskset)*2,flush=True)

def replay():
    cases=list(enumerate(rows()))
    dest=ROOT/".runs";dest.mkdir(exist_ok=True)
    start=time.monotonic()
    with tempfile.TemporaryDirectory(dir="/tmp",prefix="apbi2s-record-") as temp:
        path=Path(temp)
        # Split by index, not by test kind. Each worker processes only one simulation at a time.
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(worker,cases[j::2],path) for j in range(2)]
            for f in futures:f.result()
        with (dest/"time-replay.log").open("w") as log:
            print("REPLAY",META["commit"],"format.sv",sha256((ROOT/"format.sv").read_bytes()).hexdigest(),file=log)
            for i,_ in cases:
                log.write((path/(str(i)+".txt")).read_text())
    print("replay seconds",round(time.monotonic()-start,3),flush=True)
    from units import compare
    print(compare((dest/"time-replay.log").read_text(),dest/"time-map.tsv"))

if __name__=="__main__":
    if os.name=="nt":
        sys.exit(subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s","replay_time.py"],cwd=ROOT))
    replay()
