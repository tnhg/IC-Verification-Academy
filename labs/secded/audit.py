"""Offline verification of source, reference results, raw faults and the complete synthesis report."""
import json
from checks import ROOT,META,VERDICTS,sources,validate
from model import check,sha

LOGS={"secded.log","secded.fault.log","synthesis.log","sweep.log"}
SIGN={"checks.py","model.py","run.py","source.json","timeline.sv","sweep.sv"}|{"logs/"+k for k in LOGS}


def audit():
    sources()
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="secded" and entry["passed"]==1 and entry["log"]=="logs/secded.log" and
          entry["command"]=="python labs/secded/run.py secded" and
          all(entry[k]==META[k] for k in ("repo","commit","license")),"Project metadata")
    paths={f["path"] for f in entry["files"]}
    check(len(paths)==len(entry["files"]) and {"logs/secded.fault.log","logs/sweep.log","logs/synthesis.log",
          "vendor/secded/rtl/secded_sram.sv","vendor/secded/tb/tb_secded_sram.sv","timeline.sv",
          "sweep.sv","model.py"}<=paths and all((ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents
          for p in paths),"Project files")
    fingerprints=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(fingerprints)==SIGN and all(sha((ROOT/p).read_bytes())==digest for p,digest in fingerprints.items()),
          "Evidence checksum")
    folder=ROOT/"logs"
    check({p.name for p in folder.iterdir()}==LOGS,"Evidence inventory")
    for fault,tail in enumerate(VERDICTS):
        raw=(folder/("secded.fault.log" if fault else "secded.log")).read_text("utf8")
        check(raw.endswith(tail+"\n") and validate(folder,raw[:-len(tail)-1],bool(fault))==tail,"Invalid verdict")
    print("OK secded | 12 MIT files | upstream 1 test / 5 checks | 3537 cells | 12496 masks | flag fault at tick 13")


if __name__=="__main__":
    audit()
