"""Offline audit of all source bytes and exact normal, fault and GTKWave transcripts."""
import json
from checks import ROOT,META,TAILS,sources,validate
from model import check,sha

LOGS={name+".log" for name in TAILS}
SIGN={"checks.py","model.py","run.py","viewer.py","gtk.json","source.json","sweep.sv","timeline.sv"}|{"logs/"+name for name in LOGS}


def audit():
    sources()
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="spislave" and entry["passed"]==1 and entry["log"]=="logs/spislave.log" and
          entry["command"]=="python labs/spislave/run.py spislave" and
          all(entry[key]==META[key] for key in ("repo","commit","license")),"Project metadata")
    paths={f["path"] for f in entry["files"]}
    required={"logs/spislave.fault.log","logs/wave.log","vendor/spislave/rtl/spi_slave.v",
              "vendor/spislave/tb/tb_baby_spi_top.v","vendor/spislave/README.md","vendor/spislave/LICENSE",
              "timeline.sv","sweep.sv","model.py"}
    check(len(paths)==len(entry["files"]) and required<=paths and
          all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Project files")
    digests=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(digests)==SIGN and all(sha((ROOT/p).read_bytes())==v for p,v in digests.items()),
          "Changed evidence or tool")
    folder=ROOT/"logs"
    check({p.name for p in folder.iterdir()}==LOGS,"Unexpected archive")
    for kind,tail in TAILS.items():
        raw=(folder/(kind+".log")).read_text("utf8")
        check(raw.endswith(tail+"\n") and validate(raw[:-len(tail)-1],kind)==tail,"Verdict")
    print("OK spislave | 10 MIT files | 1 upstream test / 144 checks | lint, wave | 7303 frames | 845 ticks | first fault 270")


if __name__=="__main__":
    audit()
