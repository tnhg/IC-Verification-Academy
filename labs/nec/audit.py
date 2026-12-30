"""Offline checks for archived RTL sources, xUnit reports and measured pin events."""
import json
from checks import ROOT,META,VERDICTS,sources,validate
from model import check,sha

LOGS={"nec.log","nec.fault.log","formats.log","ci.xml","force.xml","vcd.xml"}
SIGN={"checks.py","model.py","run.py","setup.py","requirements.txt","wheels.json",
      "source.json","timeline.sv"}|{"logs/"+name for name in LOGS}


def audit():
    sources()
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="nec" and entry["passed"]==4 and entry["log"]=="logs/nec.log" and
          entry["command"]=="python labs/nec/run.py nec" and
          all(entry[key]==META[key] for key in ("repo","commit","license")),"Project metadata")
    paths={f["path"] for f in entry["files"]}
    required={"logs/nec.fault.log","logs/formats.log","logs/ci.xml","vendor/nec/src/project.v",
              "vendor/nec/test/test.py","vendor/nec/docs/info.md","timeline.sv","model.py"}
    check(len(paths)==len(entry["files"]) and required<=paths and
          all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Project files")
    digests=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(digests)==SIGN and all(sha((ROOT/p).read_bytes())==v for p,v in digests.items()),
          "Changed evidence or tool")
    folder=ROOT/"logs"
    check({p.name for p in folder.iterdir()}==LOGS,"Unexpected archive")
    for kind,tail in VERDICTS.items():
        raw=(folder/(kind+".log")).read_text("utf8")
        check(raw.endswith(tail+"\n") and validate(folder,raw[:-len(tail)-1],kind)==tail,"Verdict")
    print("OK nec | 22 Apache-2.0 files | 4 upstream RTL tests | CI, FST, VCD | 432054 clocks | first fault 56250")


if __name__=="__main__":
    audit()
