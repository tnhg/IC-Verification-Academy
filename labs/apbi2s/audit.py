"""Offline gate for original native regressions and classroom comparisons."""
import json
from setup_tools import ROOT,META,RTL,sha,sources,check
import checks
import matrix
import units
import timing

LOGS={"apbi2s.log","apbi2s.fault.log","timing.log","time-replay.log","time-map.tsv",
      "regression.log","sweep.log","sweep-pairs.log","lint.log","lint-sweep.log",
      "coverage.log","waiver-lint.log"}
CODE={"setup_tools.py","run.py","checks.py","model.py","matrix.py","extended.py","units.py",
      "timing.py","stamp.sv","replay_time.py","format.sv","probe.sv","source.json"}
SIGN=CODE|{"logs/"+k for k in LOGS}

def audit():
    sources()
    entries=json.loads((ROOT/"index.json").read_bytes())
    check(len(entries)==1,"Unexpected project count")
    item=entries[0]
    check(item["id"]=="apbi2s" and item["passed"]==2 and item["command"]=="python labs/apbi2s/run.py apbi2s"
          and item["log"]=="logs/apbi2s.log" and all(item[k]==META[k] for k in ("repo","commit","license")),
          "Project metadata")
    menu={f["path"] for f in item["files"]}
    check(len(menu)==len(item["files"]) and {"vendor/apbi2s/"+RTL,"probe.sv","logs/apbi2s.log",
          "logs/apbi2s.fault.log","logs/timing.log","logs/time-map.tsv","logs/time-replay.log"}<=menu
          and all((ROOT/k).is_file() and ROOT in (ROOT/k).resolve().parents for k in menu),"File menu")
    archive=ROOT/"logs"
    check({p.name for p in archive.iterdir()}==LOGS,"Archive inventory")
    sig=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(sig)==SIGN and all(sha((ROOT/k).read_bytes())==s for k,s in sig.items()),"Evidence fingerprint")
    for fault,name in enumerate(("apbi2s.log","apbi2s.fault.log")):
        raw=(archive/name).read_text("utf8")
        tail=checks.VERDICTS[fault]+"\n"
        check(raw.endswith(tail) and checks.validate(raw[:-len(tail)],bool(fault))+"\n"==tail,"Run verdict")
    print(timing.compare((archive/"timing.log").read_text("utf8")))
    print(units.compare((archive/"time-replay.log").read_text("utf8"),archive=archive))
    print(matrix.functionals(archive,False))
    print(matrix.functionals(archive,True))
    print(matrix.lint(archive))
    print(matrix.coverage(archive))
    print("OK apbi2s | 70 upstream files | 2 default tests | 25 APB, 3 frames | W1C priority detected step=20 tick=1065")

if __name__=="__main__":
    audit()
