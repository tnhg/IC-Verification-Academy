"""Replay the full CI, double-check every mutation, or run 200 individual seeds."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from setup_tools import ROOT,IV,META,RTL,check,shell,stage
from stimulus import replay

CI={"directed":"""iverilog -g2012 -o sim/apb_tb.vvp rtl/*.sv tb/apb_tb.sv
vvp sim/apb_tb.vvp | tee sim/apb_tb.txt
grep -q "ALL TESTS PASSED" sim/apb_tb.txt""",
    "mut-directed":"bash scripts/break_apb.sh directed",
    "random":"python3 scripts/run_random.py --seeds 200",
    "mut-random":"bash scripts/break_apb.sh random",
    "default":"bash scripts/break_apb.sh"}
OUT=ROOT/".runs/extended"
NOTE="sim/mut/apb_regs.sv:81: sorry: constant selects in always_* processes are not currently supported (all bits will be included)."


def collect(mode,work):
    base=stage(work)
    env=shell(work)

    def save(name,data):
        path=OUT/name
        payload=(data if isinstance(data,str) else json.dumps(data,indent=2)+"\n").encode()
        path.write_bytes(payload)
        check(payload==(ROOT/"logs"/name).read_bytes(),f"Fresh evidence differs from archive: {name}")

    def run(args,limit=50):
        proc=subprocess.Popen(args,cwd=base,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL,start_new_session=True)
        try:raw=proc.communicate(timeout=limit)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            proc.communicate()
            raise
        text=raw.decode("utf8").replace(str(base)+"/","").replace(str(work),"<tmp>")
        if proc.returncode or re.search(r"TIMEOUT|Error:|FATAL|warning:|error:",text,re.I):
            (OUT/"failed.log").write_bytes(text.encode())
            raise ValueError(f"{args[0]} returned {proc.returncode}, see .runs/extended/failed.log")
        return text

    def compile_tb(rtl,random):
        files=sorted(p.relative_to(base).as_posix() for p in rtl.glob("*.sv"))
        check([Path(p).name for p in files]==[Path(p).name for p in RTL],"RTL file set")
        tb="apb_rand_tb" if random else "apb_tb"
        out=base/"sim/check.vvp"
        if out.exists():out.unlink()
        msg=run(["iverilog","-g2012","-o","sim/check.vvp",*files,"tb/"+tb+".sv"]).strip()
        check(out.is_file() and out.stat().st_size and msg in ("",NOTE),"Unexpected compile result")
        return msg

    def sim(seed=0):
        return run(["vvp","sim/check.vvp"]+([f"+seed={seed}","+n=3000"] if seed else []))

    if mode in ("all","ci"):
        # Only the allowlisted commands above. The upstream script replaces sim/mut in this private copy.
        check((base/"sim/mut").resolve().parent==base/"sim","Unexpected mutation path")
        for key,cmd in CI.items():
            text=run(["bash","-eo","pipefail","-c",cmd],900)
            repo=META["repo"].split("github.com/")[1]
            save(key+".log",f"{repo} {META['commit']}\n{IV}\n$ {cmd}\n"+text.rstrip()+"\nEXIT 0\n")
            print("Replayed",key,flush=True)

    if mode in ("all","mutants"):
        rows=[]
        original=base/"rtl"
        check(not compile_tb(original,False) and "1163 checks, 0 errors\nALL TESTS PASSED" in sim(),"Directed baseline")
        check(not compile_tb(original,True) and "RESULT: PASS seed=1 checks=17109" in sim(1),"Random baseline")
        for line in (base/"scripts/break_apb.sh").read_text().splitlines():
            if not line.startswith("mutate "):continue
            _,name,file,expr=shlex.split(line)
            check(file in ("apb_regs.sv","sram_ctrl.sv"),"Unexpected target")
            changed=base/"sim/mut"
            changed.mkdir(exist_ok=True)
            for f in original.glob("*.sv"):shutil.copyfile(f,changed/f.name)
            before=(original/file).read_bytes()
            check(run(["sed","-i",expr,"sim/mut/"+file])=="","Mutation diagnostic")
            after=(changed/file).read_bytes()
            diff=[i for i,(a,b) in enumerate(zip(before.splitlines(),after.splitlines()),1) if a!=b]
            check(diff and len(before.splitlines())==len(after.splitlines()),"No changed line")
            row=dict(id=name,file=file,lines=diff,sha256=sha256(after).hexdigest())
            for rand in (False,True):
                diag=compile_tb(changed,rand)
                check(bool(diag)==name.startswith("M_"),"Unexpected compiler diagnostic")
                if diag:row["compile_note"]=diag
                # The first random seed already fails for every one of these fixed 22 mutants.
                seed=int(rand)
                text=sim(seed)
                failure=re.findall(r"(?m)^FAIL: .*$",text)
                m=re.search(r"RESULT: FAIL seed=1 checks=17109 errors=(\d+)" if rand else
                            r"1163 checks, (\d+) errors\nTESTS FAILED",text)
                check(failure and m and int(m[1])>0 and "$finish" in text and "PASS" not in text,"Missing mismatch "+name)
                row["random" if rand else "directed"]=dict(seed=seed,first=failure[0],result=m.group().replace("\n"," "))
            rows.append(row)
        check(len(rows)==22,"Mutation count")
        save("mutants.json",rows)
        print("Confirmed 22 directed and 22 random first mismatches",flush=True)

    if mode in ("all","seeds"):
        check(not compile_tb(base/"rtl",True),"Random compile output")
        rows=[]
        for seed in range(1,201):
            text=sim(seed)
            m=re.fullmatch(r"EVENTS ([a-z0-9_ =]+)\nRESULT: PASS seed=(\d+) checks=(\d+)\n.*?\$finish.*?\n?",text)
            check(m and int(m[2])==seed,"Seed identity")
            row=dict(seed=seed,checks=int(m[3]))
            row.update({k:int(v) for k,v in (kv.split("=") for kv in m[1].split())})
            check(replay(seed)==row,f"Model divergence seed={seed}")
            rows.append(row)
        save("trials.json",rows)
        print("Confirmed 200 seeds against the independent event model",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["ci","mutants","seeds","all"])
    args=parser.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "extended.py",args.mode],cwd=ROOT)
    OUT.mkdir(exist_ok=True,parents=True)
    try:
        with tempfile.TemporaryDirectory(dir=OUT,prefix="fresh-") as temp:collect(args.mode,Path(temp))
        print("PASS apbsram extended",args.mode)
        return 0
    except Exception as e:
        print("FAIL apbsram extended",args.mode,e)
        return 1


if __name__=="__main__":
    sys.exit(main())
