"""Offline audit. Uses Python's standard library and the static NMEA package list."""
from hashlib import sha256
import json

from checks import ROOT,META,check,sources,validate


def audit():
    tree=dict(sources())
    check(b"Copyright (c) 2026 Aleksandar Petos" in tree["LICENSE"] and b"MIT License" in tree["LICENSE"],
          "Missing license")
    check(all(step in tree[".github/workflows/ci.yml"] for step in
              (b"make test",b"make lint",b"tb_wave.vvp",b"wave_svg.py")),"Missing upstream steps")
    entry,=json.loads((ROOT/"index.json").read_bytes())
    check(entry["id"]=="uartvote" and all(entry[k]==META[k] for k in ("repo","license","commit")) and
          entry["command"]=="python labs/uartvote/run.py uartvote" and entry["passed"]==9 and
          entry["log"]=="logs/uartvote.log","Project metadata")
    check(all((ROOT/f["path"]).is_file() for f in entry["files"]) and
          any(f["path"]=="logs/uartvote.fault.log" for f in entry["files"]),"Missing learning file")
    manifest=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(manifest)=={"source.json","run.py","checks.py","formats.sv","samples.sv","host.sv","timeline.sv",
                          "logs/uartvote.log","logs/uartvote.fault.log","logs/samples.txt"},"Evidence inventory")
    for name,digest in manifest.items():
        check(sha256((ROOT/name).read_bytes()).hexdigest()==digest,"Evidence changed: "+name)
    validate((ROOT/"logs/uartvote.log").read_text("utf-8"),False,(ROOT/"logs/samples.txt").read_bytes())
    validate((ROOT/"logs/uartvote.fault.log").read_text("utf-8"),True)
    print("OK uartvote | 19 originals | 5 configurations | 4 probes | 320 sample combinations | first wrong vote at 296")


if __name__=="__main__":
    audit()
