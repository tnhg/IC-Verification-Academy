"""Verify complete source, archives, display data and all three execution logs offline."""
from contract import ROOT,META,VERDICTS,sources,check,sha
from checks import validate
import json

FILES={"source.json","pixels.py","contract.py","run.py","checks.py","probe.v","startup.v"}
LOGS={name+".log" for name in VERDICTS}|{name+".frames."+ext for name in ("vga","vga.fault") for ext in ("zip","json")}
NAMES=FILES|{"logs/"+key for key in LOGS}


def audit():
    sources()
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="vga" and entry["passed"]==1 and entry["log"]=="logs/vga.log" and
          entry["command"]=="python labs/vga/run.py vga" and all(k in entry["summary"] for k in ("-g2005","-g2012")) and
          all(entry[k]==META[k] for k in ("repo","commit","license")),"Index identity")
    paths={f["path"] for f in entry["files"]}
    check(len(paths)==len(entry["files"]) and {"logs/vga.fault.log","logs/vga.frames.json","logs/vga.fault.frames.json",
          "logs/language.log","vendor/vga/rtl/vga_top.v","vendor/vga/rtl/vga_timing.v","vendor/vga/sim/vga_top_tb.v",
          "probe.v","startup.v","pixels.py"}<=paths and
          all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Index files")
    digests=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(digests)==NAMES and all(sha((ROOT/p).read_bytes())==d for p,d in digests.items()),
          "Archived evidence changed")
    logs=ROOT/"logs"
    check({p.name for p in logs.iterdir()}==LOGS,"Unexpected evidence files")
    for name,verdict in VERDICTS.items():
        raw=(logs/(name+".log")).read_text("utf8")
        check(raw.endswith(verdict+"\n") and validate(logs,raw[:-len(verdict)-1],name)==verdict,"Verdict "+name)
    print("OK vga | 12 MIT files | 1 test / 8 patterns | 16 PPM files | 1260000 slots | RGB fault | Verilog 2005")


if __name__=="__main__":
    audit()
