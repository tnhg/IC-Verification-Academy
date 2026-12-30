"""Verify the archived CDC runs without starting a simulator or fetching sources."""
import json
from checks import ROOT, META, DETECTED, SUMMARY, check, sources, sha, validate

NAMES = {"source.json","checks.py","run.py","guard.sv","probe.sv",
         "logs/cdcbus.log","logs/cdcbus.fault.log","logs/upstream.log"}


def audit():
    sources()
    row,=json.loads((ROOT/"index.json").read_bytes())
    check(row["id"]=="cdcbus" and row["passed"]==12 and row["log"]=="logs/cdcbus.log" and
          row["command"]=="python labs/cdcbus/run.py cdcbus" and all(
              row[k]==META[k] for k in ("repo","commit","license")),"Index identity")
    paths={item["path"] for item in row["files"]}
    check(len(paths)==len(row["files"]) and {"probe.sv","guard.sv","logs/cdcbus.fault.log","logs/upstream.log",
          "vendor/cdcbus/rtl/req_ack_sync.sv","vendor/cdcbus/tb/tb_cdc.sv"}<=paths and all(
              (ROOT/p).is_file() and ROOT in (ROOT/p).resolve().parents for p in paths),"Index files")
    evidence=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(evidence)==NAMES and all(sha((ROOT/p).read_bytes())==digest for p,digest in evidence.items()),
          "Evidence changed")
    logs=ROOT/"logs"
    for fault,verdict in [(False,SUMMARY),(True,DETECTED)]:
        file=logs/("cdcbus.fault.log" if fault else "cdcbus.log")
        text=file.read_text("utf8")
        check(text.endswith(verdict+"\n") and validate(logs,text[:-len(verdict)-1],fault)==verdict,"Run outcome")
    print("OK cdcbus | 13 source files | make test 25/25 | 12 positive checks | 280 repeats | 44 handshake + 48 Gray | EARLY_IDLE and DELIVERY")


if __name__=="__main__":
    audit()
