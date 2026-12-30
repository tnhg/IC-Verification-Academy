"""Read-only integrity, accounting and assertion checks. No simulator needed."""
from datetime import datetime
from hashlib import sha256
import json
import re

from checks import check_probe, check_suite, require
from run import (AFTER, BEFORE, COMMANDS, DETECTED, META, PROBE, ROOT, RTL, SUMMARY,
                 SUPPLEMENT, VERSIONS, sources)
from runtime import PACKAGES


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def validate(text, fault=False):
    lines = text.splitlines()
    require(lines[0] == f"{META['repo']} @ {META['commit']}" and
            datetime.fromisoformat(lines[1]).tzinfo is not None, "Missing provenance")
    require(len(PACKAGES) == 6 and "Verilator 5.020 2024-01-01 rev (Debian 5.020-1)" in lines
            and "x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0" in lines,
            "Tool mismatch")
    require([x for x in lines if x.startswith("DEB ")] ==
            [f"DEB {k} {v['sha256']}" for k, v in PACKAGES.items()], "Package mismatch")
    wanted = VERSIONS + ([] if fault else COMMANDS + SUPPLEMENT) + [PROBE, "./obj_dir/Vprobe"]
    require([x[2:] for x in lines if x.startswith("$ ")] == wanted, "Missing or reordered command")
    require([x for x in lines if x.startswith("EXIT ")] ==
            ["EXIT 0"] * (len(wanted)-1) + ["EXIT -6" if fault else "EXIT 0"], "Unexpected exit")
    verdict = DETECTED if fault else SUMMARY
    require(lines[-1] == verdict and text.count(verdict) == 1, "Verdict mismatch")
    check_probe(text, fault)
    if fault:
        require(f"Scratch only: {RTL} {BEFORE.decode()} => {AFTER.decode()}" in lines,
                "Missing fault description")
        return
    require("Scratch only:" not in text and text.count("verilator --lint-only -Wall ") == 1,
            "Original sources or lint missing")
    require(text.count("verilator --binary --timing --assert -sv -j 0 -Wall ") == 3,
            "Upstream assertion builds missing")
    require(re.findall(r"^seed (\d+) PASS$", text, re.M) == list("12345678")
            and re.findall(r"^FILE sim/seed_(\d+)\.log$", text, re.M) == list("12345678"),
            "Incomplete upstream regression")
    wave = re.findall(r"^VCD bytes=(\d+) sha256=[a-f0-9]{64}$", text, re.M)
    require(len(wave) == 1 and int(wave[0]) > 100000, "Missing waveform receipt")
    require(check_suite(text) == "COVERAGE main=22/22 wave=14/22 original_seed_histograms=1/8 "
            "simulator_seed_histograms=8/8" and check_suite(text) in lines, "Wrong coverage summary")
    require("  good 1407  bad 595  repeated 1407  dropped(ovf) 0" in lines and
            "  good 444  bad 158  repeated 342  dropped(ovf) 102" in lines, "Lesson totals changed")


def audit():
    original = dict(sources())
    require(len(original) == 20 and "sim/Makefile" in original and ".github/workflows/ci.yml" in original
            and b"Copyright (c) 2026 George Kostopoulos" in original["LICENSE"]
            and original["tb/nmea_sva.sv"].count(b"  `CHK(") == 13,
            "Incomplete vendor snapshot")
    record, = json.loads(read("index.json"))
    require(all(record[k] == META[k] for k in ("repo", "commit", "license")), "Project mismatch")
    require(record["id"] == "nmea" and record["passed"] == 11 and
            record["command"] == "python labs/nmea/run.py nmea" and record["log"] == "logs/nmea.log",
            "Unexpected project fields")
    require(all((ROOT / f["path"]).is_file() for f in record["files"]) and
            any(f["path"] == "logs/nmea.fault.log" for f in record["files"]), "Missing lesson source")
    evidence = json.loads(read("evidence.json"))
    require(set(evidence) == {"source.json", "packages.json", "runtime.py", "run.py", "checks.py",
                              "probe.sv", "logs/nmea.log", "logs/nmea.fault.log",
                              "logs/coverage-gap.log"}, "Incomplete evidence")
    for rel, digest in evidence.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Changed evidence: " + rel)
    validate(read("logs/nmea.log"))
    validate(read("logs/nmea.fault.log"), fault=True)
    gap = read("logs/coverage-gap.log")
    require("tb_nmea_core: seed=7 n=500 err=0%" in gap and
            re.findall(r"^  inject INJ_\w+ +(\d+)$", gap, re.M) == ["500"]+["0"]*7 and
            "good 502  bad 0  repeated 502  dropped(ovf) 0" in gap and
            gap.count("ERROR:")==1 and "ERROR: 7 coverage bins not hit" in gap and
            "\nTEST FAILED (1 errors)\n" in gap and "\nEXIT 2\n" in gap and "TEST PASSED" not in gap,
            "The intentional stimulus-coverage failure must be unambiguous")
    print("OK nmea: 20 source files, 13 bound assertions, 19 coverage reports, "
          "26 probe ticks, changed byte detected at tick 5")


if __name__ == "__main__":
    audit()
