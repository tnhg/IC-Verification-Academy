"""Offline checks. Only the two package catalogues and Python 3 are required."""
from hashlib import sha256
import json

from checks import ROOT,META,check,sources,validate
from model import CONFIGS,plan,initial,merge

NAMES={"source.json","run.py","checks.py","model.py","probe.sv","logs/cachewb.log",
       "logs/cachewb.fault.log","logs/masks.txt","logs/writes.txt","logs/fault-writes.txt","logs/synth.log"}


def audit():
    tree=dict(sources())
    check(b"Copyright (c) 2026 Andrew" in tree["LICENSE"] and b"MIT License" in tree["LICENSE"],"Missing license")
    check(all(stage in tree[".github/workflows/ci.yml"] for stage in
              (b"ways: [1, 2, 4, 8]",b"vvp cache_tb.vvp",b"verilator --lint-only",b"memory -nomap")), "Incomplete CI")
    row,=json.loads((ROOT/"index.json").read_bytes())
    check(row["id"]=="cachewb" and all(row[k]==META[k] for k in ("repo","commit","license")) and
          row["command"]=="python labs/cachewb/run.py cachewb" and row["passed"]==32 and
          row["log"]=="logs/cachewb.log","Project metadata")
    files={f["path"] for f in row["files"]}
    check({"logs/cachewb.fault.log","logs/masks.txt","logs/fault-writes.txt","probe.sv","model.py"}<=files and
          all(ROOT in (ROOT/f).resolve().parents and (ROOT/f).is_file() for f in files),"Missing learning file")
    manifest=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(manifest)==NAMES,"Evidence inventory")
    for name,digest in manifest.items():
        check(sha256((ROOT/name).read_bytes()).hexdigest()==digest,"Evidence changed: "+name)
    path=ROOT/"logs"
    validate((path/"cachewb.log").read_text("utf-8"),False,
             {name:(path/name).read_bytes() for name in ("masks.txt","writes.txt","synth.log")})
    validate((path/"cachewb.fault.log").read_text("utf-8"),True,
             {"fault-writes.txt":(path/"fault-writes.txt").read_bytes()})
    # Check boundary coverage and final architectural state independently of predicted victims.
    records=iter((path/"writes.txt").read_text("ascii").splitlines())
    for w,s,n in CONFIGS:
        coverage=set()
        cpu={}
        memory={}
        for r in plan((w,s,n)):
            if r.req and r.we:
                a=r.addr
                coverage.add((a//(4*n)%s,a//4%n,r.be))
                old=cpu.get(a,initial(a)).to_bytes(4,"little")
                new=r.data.to_bytes(4,"little")
                cpu[a]=int.from_bytes(bytes(new[i] if r.be>>i&1 else old[i] for i in range(4)),"little")
            if r.wr and r.ack:
                address,data=next(records).split()
                memory[int(address,16)]=int(data,16)
        check(coverage=={(g,k,m) for g in (0,s-1) for k in range(n) for m in range(16)} and
              max(cpu)==0xfffffffc,"Boundary hole")
        check(all(memory.get(a,initial(a))==value for a,value in cpu.items()) and
              all(cpu.get(a,initial(a))==value for a,value in memory.items()),"Memory visibility")
    check(sum(1 for _ in records)==64,"Missing four-beat mask writebacks")
    print("OK cachewb | 11 originals | 4 original configurations | 12 geometries | 16 masks | writeback detected at 17")


if __name__=="__main__":
    audit()
