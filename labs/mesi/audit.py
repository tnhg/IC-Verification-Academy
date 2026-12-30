"""Audit the fixed source and archived results offline."""
import json
from checks import ROOT, META, sources, check, sha, validate, SUCCESS, DETECTED

FILES={"source.json","checks.py","formal.py","oracle.py","runtime.py","run.py","activation.svh","probe.sv"}
LOGS={"formal.zip","formal.fault.zip","formal.log","formal.fault.log","mesi.log","mesi.fault.log",
      "ownership.vcd","counterexample.vcd"}
NAMES=FILES|{"logs/"+name for name in LOGS}


def audit():
    sources()
    row,=json.loads((ROOT/"index.json").read_bytes())
    check(row["id"]=="mesi" and row["passed"]==4 and row["log"]=="logs/mesi.log" and
          row["command"]=="python labs/mesi/run.py mesi" and
          all(row[k]==META[k] for k in ("repo","commit","license")),"Index")
    paths={item["path"] for item in row["files"]}
    check(len(paths)==len(row["files"]) and {"logs/mesi.fault.log","logs/formal.log","logs/formal.fault.log",
          "vendor/mesi/rtl/mesi_multi_cache.v","vendor/mesi/rtl/mesi_cache_core.v","probe.sv","activation.svh"}<=paths
          and all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Index paths")
    evidence=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(evidence)==NAMES and all(sha((ROOT/name).read_bytes())==digest for name,digest in evidence.items()),
          "Archived evidence changed")
    logs=ROOT/"logs"
    for fault,verdict in [(False,SUCCESS),(True,DETECTED)]:
        text=(logs/("mesi.fault.log" if fault else "mesi.log")).read_text("utf8")
        check(text.endswith(verdict+"\n") and validate(logs,text[:-len(verdict)-1],fault)==verdict,"Missing verdict")
    print("OK mesi | 11 files | 4 formal tasks | 2 k-inductions | 3+19 original covers | 36 antecedents | 177 edges | P2/P8 and NEXT_STATE")


if __name__=="__main__":
    audit()
