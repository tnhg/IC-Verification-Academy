"""Verify the 24 pinned files, UVM raw logs and both pin-level simulations offline."""
import json
from checks import ROOT,META,sources,check,sha,validate,SUCCESS,DETECTED,names

FILES={"source.json","checks.py","runtime.py","run.py","probe.sv"}
LOGS={"memuvm.log","memuvm.fault.log",*names(False).values(),*names(True).values()}
NAMES=FILES|{"logs/"+key for key in LOGS}


def audit():
    sources()
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="memuvm" and entry["passed"]==3 and entry["log"]=="logs/memuvm.log" and
          entry["command"]=="python labs/memuvm/run.py memuvm" and
          all(entry[k]==META[k] for k in ("repo","commit","license")),"Index identity")
    paths={f["path"] for f in entry["files"]}
    check(len(paths)==len(entry["files"]) and {"logs/memuvm.fault.log","logs/seed-1.fault.log",
          "vendor/memuvm/rtl/sync_memory.sv","vendor/memuvm/tb/mem_pkg.sv","probe.sv"}<=paths and
          all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Index files")
    digests=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(digests)==NAMES and all(sha((ROOT/p).read_bytes())==d for p,d in digests.items()),
          "Archived evidence changed")
    logs=ROOT/"logs"
    for fault,verdict in [(False,SUCCESS),(True,DETECTED)]:
        raw=(logs/("memuvm.fault.log" if fault else "memuvm.log")).read_text("utf8")
        check(raw.endswith(verdict+"\n") and validate(logs,raw[:-len(verdict)-1],fault)==verdict,"Verdict")
    print("OK memuvm | 24 files | 3 upstream seeds | UVM 414 ops | 32768 vectors | RDATA + HOLD")


if __name__=="__main__":
    audit()
