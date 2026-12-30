"""Offline source, run matrix and trace checks. No simulator, downloads or installation."""
import json

from checks import ROOT, META, GROUPS, configs, digest, check, sources, validate

TABLES = {name for mode in GROUPS for _, _, name in configs(mode)} | {"coverage.csv"}
NAMES = {"source.json", "run.py", "runtime.py", "packages.json", "checks.py", "oracle.py", "probe.sv",
         "logs/apbscore.log", "logs/apbscore.fault.log"} | {"logs/"+name for name in TABLES}


def audit():
    source = dict(sources())
    check(len(source)==29 and b"Copyright (c) 2026 Manasa Ashwathappa" in source["LICENSE"]
          and b"MIT License" in source["LICENSE"], "License or source inventory mismatch")
    row, = json.loads((ROOT/"index.json").read_bytes())
    check(row["id"]=="apbscore" and all(row[k]==META[k] for k in ("repo","commit","license")) and
          row["command"]=="python labs/apbscore/run.py apbscore" and row["passed"]==50 and
          row["log"]=="logs/apbscore.log", "Project metadata")
    paths = {f["path"] for f in row["files"]}
    check({"logs/apbscore.fault.log","logs/coverage.csv","probe.sv","oracle.py","vendor/apbscore/tb/scoreboard.sv"} <= paths
          and all(ROOT in (ROOT/f).resolve().parents and (ROOT/f).is_file() for f in paths), "Missing learning file")
    manifest = json.loads((ROOT/"evidence.json").read_bytes())
    check(set(manifest)==NAMES, "Evidence inventory")
    for name, expected in manifest.items():
        check(digest((ROOT/name).read_bytes())==expected, "Changed evidence "+name)
    logs = ROOT / "logs"
    files = {name:(logs/name).read_bytes() for name in TABLES}
    validate((logs/"apbscore.log").read_text("utf-8"),False,files)
    validate((logs/"apbscore.fault.log").read_text("utf-8"),True,{})
    print("OK apbscore | 29 originals | 50 normal + 10 seeded runs | 31 bins | 46732 transfers | bad data 8 -> 9")


if __name__=="__main__":
    audit()
