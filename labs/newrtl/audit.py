"""Audit pinned sources, exact upstream results, traces and the negative control offline."""
from hashlib import sha256
from io import StringIO
import json
import re

from run import (BENCHES, FAULT, FREEZE, MISMATCH, OBSERVED, ROOT, SOURCE,
                 SUMMARY, TIES, check_xml, verified_sources)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def trace(text):
    rows = re.findall(r"(?m)^TRACE tick=(\d+) out=(\d+) ready=(\d) last=(\d) data=([0-9a-f]{16})$", text)
    return [(int(tick), int(row), int(ready), int(last), int(data, 16))
            for tick, row, ready, last, data in rows]


def audit():
    sources = list(verified_sources())
    require(len(sources) == 14, "Incomplete pinned snapshot")
    require("Copyright (c) 2026 Smit Arekar" in read("vendor/systolic/LICENSE"), "Missing MIT notice")
    paths = {"run.py", "rounding.py", "stream_checks.sv", "setup.sh", "unpack.py",
             "requirements.txt", "source.json", "logs/systolic.log",
             "logs/systolic.upstream.log", "logs/systolic.fault.log"}
    evidence = json.loads(read("evidence.json"))
    require(set(evidence) == paths, "Missing evidence")
    for path in paths:
        require(sha256((ROOT / path).read_bytes()).hexdigest() == evidence[path], f"Changed {path}")
    record, = json.loads(read("index.json"))
    for key in ("repo", "commit"):
        require(record[key] == SOURCE[key], f"Wrong {key}")
    require(record["id"] == "systolic" and record["license"] == "MIT" and record["passed"] == 8
            and record["log"] == "logs/systolic.log", "Bad project metadata")
    for entry in record["files"]:
        require((ROOT / entry["path"]).is_file(), f"Missing file {entry['path']}")
    good = read(record["log"])
    original = read("logs/systolic.upstream.log")
    bad = read("logs/systolic.fault.log")
    for text in (good, original, bad):
        require(text.startswith(f"{SOURCE['repo']} @ {SOURCE['commit']}\n"), "Wrong upstream commit")
    for text in (good, original):
        require(not re.search(r"(?i)\b(?:warning|error|critical|traceback|fatal|failed|fail)\b(?![= ]0)",
                              text.replace(SUMMARY, "")), "Unexpected diagnostic")
        for name, count in BENCHES:
            require(text.splitlines().count(f"{name.upper()} TB: PASS ({count} checks)") == 1,
                    f"Incomplete directed test {name}")
        for marker in ("$ make -C sim unit", "3.11.13 2.0.1 1.26.4", "golden_model.py self-check: PASS",
                       "Icarus Verilog version 12.0", "directed_identity_adjacent: PASS",
                       "randomized_matmul: PASS (20/20 trials", "randomized_saturating: PASS (10/10 trials",
                       "TESTS=3 PASS=3 FAIL=0 SKIP=0", FREEZE):
            require(text.count(marker) == 1, f"Missing or repeated marker {marker!r}")
        xml, = re.findall(r"<testsuites\b.*?</testsuites>", text, re.S)
        check_xml(StringIO(xml))
    require(all(marker in good for marker in (TIES, SUMMARY, "SATURATION PASS limits=4",
            "MODEL boundaries=16 negative_ties=-1,-2")) and MISMATCH not in good, "Revision not verified")
    require(all(marker in original for marker in (MISMATCH, OBSERVED, "MODEL boundaries=16 negative_ties=0,-1"))
            and "extended = {" not in original and SUMMARY not in original, "Baseline not verified")
    expected = []
    for row in range(12):
        data = sum((lane * 256 + row + 1) << (16 * lane) for lane in range(4))
        for tick in ([7, 8, 9, 10, 11, 12] if row == 0 else [24, 25, 26] if row == 11
                     else [12 + row + int(row >= 3)]):
            expected.append((tick, row, int(12 <= tick < 24 or tick == 26), int(row == 11), data))
    end = [(9, 2, 1, 1, 0x00020001FFFFFFFE)]
    corrected = [(7, 0, 1, 0, 0xFFFFFFFF), (8, 1, 1, 0, 0x0002FFFE00010001)]
    before = [(7, 0, 1, 0, 0xFFFF), (8, 1, 1, 0, 0x0002FFFF00010001)]
    require(trace(good) == expected + corrected + end, "Wrong data, handshake, last or timing")
    require(trace(original) == expected + before + end, "Wrong baseline trace")
    require(trace(bad) == expected[:1] and bad.count("FATAL:") == 1 and "PASS" not in bad and
            re.search(r"FATAL: stream_checks\.sv:\d+: " + re.escape(FAULT), bad) and
            bad.strip().endswith("DETECTED systolic | " + FAULT), "Missing stall detection")
    print("OK systolic: 14 source files, 6 upstream + 2 SV tests, model self-check and stall detection")


if __name__ == "__main__":
    audit()
