"""Audit source integrity, generated rows and both frozen timelines offline."""
from hashlib import sha256
import json

from checks import ROOT,META,check,sources,validate,reports


def audit():
    tree=dict(sources())
    check(b"Copyright (c) 2026 vishrutsharma777" in tree["LICENSE"] and b"MIT License" in tree["LICENSE"],
          "Missing license")
    check(b"node demo/check_model.js" in tree[".github/workflows/pages.yml"],"Missing model check")
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="manchester" and all(entry[k]==META[k] for k in ("repo","license","commit")) and
          entry["command"]=="python labs/manchester/run.py manchester" and entry["passed"]==10 and
          entry["log"]=="logs/manchester.log","Project metadata")
    files={f["path"] for f in entry["files"]}
    check({"logs/manchester.fault.log","logs/pairs.txt","logs/sweep.txt"}<=files and
          all(ROOT in (ROOT/f).resolve().parents and (ROOT/f).is_file() for f in files),"Missing learning file")
    manifest=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(manifest)=={"source.json","run.py","checks.py","pairs.sv","stalls.sv","sweep.sv","timeline.sv",
                          "logs/manchester.log","logs/manchester.fault.log","logs/pairs.txt","logs/sweep.txt",
                          "logs/prbs_rtl.txt","logs/link_results.csv"},"Evidence inventory")
    for name,digest in manifest.items():
        check(sha256((ROOT/name).read_bytes()).hexdigest()==digest,"Evidence changed: "+name)
    validate((ROOT/"logs/manchester.log").read_text("utf-8"),False,
             {name:(ROOT/"logs"/name).read_bytes() for name in reports()})
    validate((ROOT/"logs/manchester.fault.log").read_text("utf-8"),True)
    print("OK manchester | 20 originals | 5 rates | 4096 bits | 32 pairs | 4096 schedules | 3241 injections | 2 timelines")


if __name__=="__main__":
    audit()
