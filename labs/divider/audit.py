"""Offline integrity and assertion audit for the standalone divider lesson."""
from hashlib import sha256
from io import StringIO
import json
import re

from run import (FAULT, META, ORIGINAL, RESET, ROOT, SELECT_NOTICE, SUMMARY,
                 TRACE, WIDTHS, check_xml, verified_sources)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def traces(text):
    return [tuple(map(int, row)) for row in re.findall(
        r"(?m)^TRACE tick=(\d+) count=(\d+) q=(\d+) r=(\d+) done=([01])$", text)]


def check_suite(text):
    for marker in ("Icarus Verilog version 12.0", "Running tests with cocotb v1.9.2",
                   "TESTS=1 PASS=1 FAIL=0 SKIP=0", "UPSTREAM PASS test_divider width=4 valid_pairs=240",
                   TRACE, RESET):
        require(text.count(marker) == 1, "Missing or duplicate marker " + marker)
    xml, = re.findall(r"<testsuites\b.*?</testsuites>", text, re.S)
    check_xml(StringIO(xml))
    for w in WIDTHS:
        n = 2**w * (2**w - 1)
        require(text.count(f"SWEEP PASS width={w} pairs={n} latency={w}") == 1, f"Bad width {w}")
    require(traces(text) == [(1, 3, 0, 1, 0), (2, 2, 1, 0, 0),
                             (3, 1, 2, 0, 0), (4, 0, 4, 1, 1)], "Bad 13/3 trace")
    require("FATAL:" not in text, "Unexpected fatal diagnostic")


def audit():
    files = dict(verified_sources())
    require(set(files) == {"LICENSE", "README.md", "rtl/divider.sv", "tb/test_divider.py"},
            "Incomplete upstream repository")
    require(b"Copyright (c) 2026 N Deekshitha" in files["LICENSE"], "MIT notice missing")
    record, = json.loads(read("index.json"))
    for key in ("repo", "commit", "license"):
        require(record[key] == META[key], f"Bad {key}")
    require(record["id"] == "divider" and record["passed"] == 6 and
            record["log"] == "logs/divider.log", "Wrong project metadata")
    for item in record["files"]:
        require((ROOT / item["path"]).is_file(), "Missing source " + item["path"])
    expected = {"run.py", "source.json", "probes.sv", "logs/divider.log",
                "logs/divider.upstream.log", "logs/divider.fault.log"}
    evidence = json.loads(read("evidence.json"))
    require(set(evidence) == expected, "Bad evidence inventory")
    for rel, digest in evidence.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Changed evidence " + rel)
    good = read(record["log"])
    raw = read("logs/divider.upstream.log")
    bad = read("logs/divider.fault.log")
    for text in (good, raw, bad):
        require(text.startswith(f"{META['repo']} @ {META['commit']}\n"), "Wrong project or commit")
        body = text.replace(ORIGINAL, "").replace(SUMMARY, "")
        if text == raw:
            line = "rtl/divider.sv:33: " + SELECT_NOTICE + "\n"
            require("Scratch only:" not in text and text.count(line) == 12, "Changed original compile")
            body = body.replace(line, "")
        require(not re.search(r"(?i)\b(?:warning|error|critical|traceback|sorry|failed|fail)\b(?![= ]0)"
                              r"|DeprecationWarning", body), "Unexpected diagnostic")
    check_suite(good)
    check_suite(raw)
    require(good.strip().endswith(SUMMARY) and raw.strip().endswith(ORIGINAL), "Bad suite status")
    require(re.findall(r"(?m)^LINT PASS width=(\d+)$", good) == ["2", "4", "8"], "Missing lint")
    require("Verilator 4.038" in good, "Wrong lint tool")
    require(traces(bad) == [(1, 3, 0, 1, 0), (2, 2, 0, 3, 0)] and "PASS" not in bad
            and bad.count("FATAL:") == 1
            and re.search(r"FATAL: probes\.sv:\d+: " + re.escape(FAULT), bad)
            and bad.strip().endswith("DETECTED divider | " + FAULT), "Bad fault diagnosis")
    print("OK divider: 4 upstream files, 6 tests, 65532 independent pairs, raw comparison and fault")


if __name__ == "__main__":
    audit()
