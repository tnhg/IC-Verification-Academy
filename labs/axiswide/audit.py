"""Offline integrity and semantic checks for the complete stream regression."""
from hashlib import sha256
import json
import re

from run import (DETECTED, META, PACKETS, RECEIPTS, RESET, ROOT, RTL, SUMMARY,
                 SWEEPS, WHEEL, check_receipts, check_suite, check_trace,
                 clean, require, sources)


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def validate(text, fault=False, full=False):
    require(text.startswith(f"{META['repo']} @ {META['commit']}\n"), "Wrong project")
    require("Icarus Verilog version 12.0 (stable)" in text and
            "Icarus Verilog runtime version 12.0 (stable)" in text, "Wrong runtime")
    verdict = DETECTED if fault else SUMMARY
    require(text.rstrip().endswith(verdict) and text.count(verdict) == 1, "Verdict mismatch")
    clean(text.replace(verdict, ""))
    check_trace(text, fault)
    exits = re.findall(r"^EXIT (\d+)$", text, re.M)
    if fault:
        require(exits == ["0", "1"] and "Scratch only: " + RTL in text and
                "m_keep_r <= pop_keep; => m_keep_r <= {M_BYTES{1'b1}};" in text,
                "Wrong mutation or unexpected program exit")
        return
    require(exits == ["0"] * (10 if full else 9), "Unexpected exit sequence")
    require("Scratch only:" not in text and "Python 3.11.13" in text and
            "python3 scripts/run_tests.py\n" in text and "scripts/ppa_report.py --check\n" in text,
            "Missing upstream execution")
    require(text.count("VVP verified=1255 unique_builds=204 exit_nonzero=0 sha256=" + RECEIPTS) == 1,
            "Missing simulator receipts")
    if full:
        require("$ make all\n" in text and "Verilator 5.054" in text and
                "Verilator wheel SHA256 " + WHEEL in text and
                "lint: 68/68 parameter sets clean (14 modules)" in text, "Lint missing")
    else:
        require("$ make test\n" in text, "Not the complete regression")
    check_suite(text)
    for marker in (PACKETS, RESET, *SWEEPS.values()):
        require(text.count(marker) == 1, "Missing independent check " + marker)
    require(text.count("$finish called at") == 4, "Unfinished probe")


def audit():
    original = dict(sources())
    require(len(original) == 53 and b"Copyright (c) 2026 Omar Elsayed" in original["LICENSE"]
            and "scripts/run_tests.py" in original and RTL in original, "Missing upstream files")
    record, = json.loads(read("index.json"))
    for key in ("repo", "commit", "license"):
        require(record[key] == META[key], "Wrong upstream " + key)
    require(record["id"] == "axiswide" and record["passed"] == 1259
            and record["command"] == "python labs/axiswide/run.py axiswide"
            and record["log"] == "logs/axiswide.log", "Wrong project metadata")
    for entry in record["files"]:
        require((ROOT / entry["path"]).is_file(), "Missing lesson file")
    manifest = json.loads(read("evidence.json"))
    require(set(manifest) == {"source.json", "run.py", "probes.sv", "logs/axiswide.log",
                             "logs/axiswide.all.log", "logs/axiswide.fault.log",
                             "logs/axiswide.receipts.log"}, "Wrong evidence inventory")
    for path, digest in manifest.items():
        require(sha256((ROOT / path).read_bytes()).hexdigest() == digest, "Changed evidence: " + path)
    check_receipts((ROOT / "logs/axiswide.receipts.log").read_bytes())
    validate(read(record["log"]))
    validate(read("logs/axiswide.all.log"), full=True)
    validate(read("logs/axiswide.fault.log"), fault=True)
    print("OK axiswide: 53 original files, 1255 simulator receipts, 68 lint sets, "
          "4 independent probes, masked tail fault detected on transfer")


if __name__ == "__main__":
    audit()
