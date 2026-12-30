"""Verify source tree, fixed evidence, simulator outputs and reference trace without a simulator or network."""
import json
from runtime import ROOT,packages,plots
from contract import DISPLAY,META,check,sha,sources
from checks import VERDICTS,validate

FILES={"source.json","runtime.py","contract.py","run.py","checks.py","oracle.py","probe.sv","packages.json","plot.json"}
LOGS={"python-version.log"}
for name,entries in DISPLAY.items():
    LOGS.update([name+".log",name+".tar.xz",*entries])
NAMES=FILES|{"logs/"+key for key in LOGS}


def audit():
    sources()
    packages()
    plots()
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="banks" and entry["passed"]==15 and entry["log"]=="logs/banks.log" and
          entry["command"]=="python labs/banks/run.py banks" and
          all(entry[k]==META[k] for k in ("repo","commit","license")),"Index identity")
    paths={f["path"] for f in entry["files"]}
    check(len(paths)==len(entry["files"]) and {"logs/banks.fault.log","logs/T4.fault.log","logs/banks.full.log",
          "vendor/banks/rtl/scratchpad_top.sv","vendor/banks/tb/env/scoreboard.py","probe.sv","oracle.py"}<=paths
          and all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Index files")
    digests=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(digests)==NAMES and all(sha((ROOT/p).read_bytes())==d for p,d in digests.items()),
          "Archived evidence changed")
    logs=ROOT/"logs"
    check({p.name for p in logs.iterdir()}==LOGS,"Unexpected log files")
    for name,verdict in VERDICTS.items():
        raw=(logs/(name+".log")).read_text("utf8")
        check(raw.endswith(verdict+"\n") and validate(logs,raw[:-len(verdict)-1],name)==verdict,"Verdict "+name)
    print("OK banks | MIT 56 files | 15 smoke | 1520 matrix | 9 mutations | 23 coverage | 7 formal | FST + plot + synth | 5266 cycles | C0 tick 5")


if __name__=="__main__":
    audit()
