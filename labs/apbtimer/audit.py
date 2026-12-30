"""Offline verification of the source archive, reproduced plots and timer timeline."""
from datetime import datetime
from hashlib import sha256
import json
import re

from checks import CASES, EDGES, MISMATCH, check_trace, clean, require
from extras import PACKAGES, ROOT
from run import (BUILD, DETECTED, META, PLAY, PLOTS, RTL, SUMMARY, SYNTH,
                 UPSTREAM, YOSYS, sources)


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def validate(text, fault=False, full=False):
    lines = text.splitlines()
    require(lines[0] == f"{META['repo']} @ {META['commit']}"
            and datetime.fromisoformat(lines[1]).tzinfo is not None, "Missing provenance")
    require("Icarus Verilog version 12.0 (stable) ()" in lines
            and "Icarus Verilog runtime version 12.0 (stable) ()" in lines, "Wrong runtime")
    clean(text.replace(MISMATCH, "") if fault else text)
    commands = [BUILD.format("timeline"), PLAY]
    if not fault:
        commands = (["make figures"] + (["yosys -V", "make synth xc7"] if full else [])
                    + [BUILD.format("boundary")] + ["vvp -N boundary.vvp +" + key for key in CASES]
                    + commands)
    require([x[2:] for x in lines if x.startswith("$ ")] == commands, "Unexpected command list")
    require([x for x in lines if x.startswith("EXIT ")] ==
            ["EXIT 0"] * (len(commands)-1) + ["EXIT 1" if fault else "EXIT 0"], "Unexpected exit")
    verdict = DETECTED if fault else SUMMARY
    require(lines[-1] == verdict and text.count(verdict) == 1, "Missing or repeated verdict")
    segment = text.split("$ " + PLAY + "\n")[1].split("EXIT ")[0]
    check_trace(segment, fault)
    require(text.count("TRACE tick=") == (15 if fault else 31), "Extra observations")
    if fault:
        require(f"Scratch only: {RTL} running RELOAD write restarts COUNT" in lines
                and text.count(MISMATCH) == 1 and "TIMELINE PASS" not in text, "Wrong mutation or failure")
        return
    require("Scratch only:" not in text and text.count(UPSTREAM) == 1
            and EDGES in lines and "python3 scripts/trace.py" in lines, "Upstream run missing")
    require(len(re.findall(r"^VCD bytes=858156 sha256=[a-f0-9]{64}$", text, re.M)) == 1, "Bad VCD receipt")
    require([x for x in lines if x.startswith("REGENERATED ")] ==
            [f"REGENERATED docs/{p}.svg " + META["files"][f"docs/{p}.svg"] for p in PLOTS],
            "Missing or stale plot")
    for name, (marker, stamp) in CASES.items():
        receipt = f"$ vvp -N boundary.vvp +{name}\n{marker}\nboundary.sv:113: $finish called at {stamp} (1ps)\nEXIT 0"
        require(text.count(receipt) == 1, name)
    if full:
        require([x for x in lines if x.startswith("DEB ")] ==
                [f"DEB {name} {spec['sha256']}" for name, spec in PACKAGES.items()], "Missing packages")
        require(len(PACKAGES) == 8 and text.count(YOSYS) == 3, "Wrong synthesis version")
        for name, out, cells in SYNTH:
            header = f"REPORT {name} cells={cells} json_sha256="
            require(text.count(header) == 1, "Missing netlist receipt")
            report = text.split(header)[1].split("6. Executing JSON backend.")[0]
            require(re.match("[0-9a-f]{64}\n", report)
                    and "Found and reported 0 problems." in report
                    and int(re.findall(r"Number of cells:\s+(\d+)", report)[-1]) == cells,
                    f"Bad {name} statistics")


def audit():
    files = dict(sources())
    require(len(files) == 20 and "tb/tb.sv" in files and RTL in files and "Makefile" in files and
            "scripts/trace.py" in files and ".github/workflows/verify.yml" in files
            and b"Copyright (c) 2026 Nitishkumar Patil" in files["LICENSE"], "Incomplete vendor snapshot")
    entry, = json.loads(read("index.json"))
    require(all(entry[key] == META[key] for key in ("repo", "commit", "license")), "Wrong metadata")
    require(entry["id"] == "apbtimer" and entry["passed"] == 5
            and entry["command"] == "python labs/apbtimer/run.py apbtimer"
            and entry["log"] == "logs/apbtimer.log", "Wrong project fields")
    require(all((ROOT / f["path"]).is_file() for f in entry["files"])
            and any(f["path"] == "logs/apbtimer.fault.log" for f in entry["files"]), "Missing lesson source")
    manifest = json.loads(read("evidence.json"))
    require(set(manifest) == {"source.json", "packages.json", "run.py", "extras.py", "checks.py",
                              "timeline.sv", "boundary.sv", "logs/apbtimer.log",
                              "logs/apbtimer.all.log", "logs/apbtimer.fault.log"}, "Bad evidence inventory")
    for rel, digest in manifest.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Changed evidence: " + rel)
    validate(read("logs/apbtimer.log"))
    validate(read("logs/apbtimer.all.log"), full=True)
    validate(read("logs/apbtimer.fault.log"), fault=True)
    print("OK apbtimer: 20 originals, 669 APB transfers, 6 exact plots, 4 probes, "
          "2 synthesis jobs, wrong reload detected on tick 14")


if __name__ == "__main__":
    audit()
