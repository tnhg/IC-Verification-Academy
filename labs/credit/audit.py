"""Verify frozen upstream sources, original VCDs, all UVM controls and raw coverage, offline."""
import json

from checks import SUMMARY, DETECTED, verify
from review import PASS, verify_full
from suite import ROOT, META, check, sha, sources

FILES = {"build.log","commands.log","directed.zip","upstream.zip","databases.tar.xz",
         "credit.log","credit.fault.log","credit.full.log","coverage.csv","uvm-reset.log","uvm-stall.log",
         "uvm-order.log","uvm-infra.log"}
NAMES = {"logs/"+n for n in FILES} | {"source.json","suite.py","checks.py","runtime.py","full.py","run.py",
                                      "review.py","databases.py","oracle.py","probe.sv"}


def audit():
    raw = dict(sources())
    check(len(raw)==54 and b"Apache License" in raw["LICENSE"] and b"Version 2.0" in raw["LICENSE"],
          "License or source inventory")
    row, = json.loads((ROOT/"index.json").read_bytes())
    check(row["id"]=="credit" and row["passed"]==14 and row["log"]=="logs/credit.log"
          and all(row[k]==META[k] for k in ("repo","commit","license"))
          and row["command"]=="python labs/credit/run.py credit","Project identity")
    paths = {item["path"] for item in row["files"]}
    check({"probe.sv","logs/credit.fault.log","logs/credit.full.log","logs/uvm-reset.log","logs/coverage.csv",
           "vendor/credit/tb/uvm/scoreboard/cb_scoreboard.sv"} <= paths
          and all(ROOT in (ROOT/p).resolve().parents and (ROOT/p).is_file() for p in paths),"Missing learning file")
    manifest = json.loads((ROOT/"evidence.json").read_bytes())
    check(set(manifest)==NAMES,"Evidence inventory")
    for name,digest in manifest.items():
        check(sha((ROOT/name).read_bytes())==digest,"Evidence changed: "+name)
    logs = ROOT/"logs"
    for fault,verdict in [(False,SUMMARY),(True,DETECTED)]:
        text = (logs/("credit.fault.log" if fault else "credit.log")).read_text("utf8")
        check(text.endswith(verdict+"\n") and verify(logs,text[:-len(verdict)-1],fault)==verdict,"Probe "+verdict)
    report,files = verify_full(logs)
    check((logs/"credit.full.log").read_text("utf8")==report+PASS+"\n","Full report")
    for name,data in files.items():
        check((logs/name).read_bytes()==data,"Broken extraction "+name)
    print("OK credit | 54 files | 14 directed | 180328 cycles | UVM 11 seeds | 27 databases | covergroup 52/52 | 10 detections")


if __name__=="__main__":
    audit()
