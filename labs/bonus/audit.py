"""Offline integrity check for the CORDIC experiment and its negative control."""
import hashlib
import json
import re

from run import ROOT, SOURCE, verified_sources, EXPECTED_FAULT


def audit():
    files = list(verified_sources())
    record, = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    if record["commit"] != SOURCE["commit"] or record["repo"] != SOURCE["repo"] or record["passed"] != 11:
        raise ValueError("Incorrect source or regression count")
    for path, digest in json.loads((ROOT / "evidence.json").read_text()).items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Changed evidence: {path}")
    for item in record["files"]:
        if not (ROOT / item["path"]).is_file():
            raise FileNotFoundError(item["path"])
    text = (ROOT / record["log"]).read_text(encoding="utf-8")
    if SOURCE["commit"] not in text or re.search(r"(?m)\b(?:ERROR|WARNING|CRITICAL|Traceback)\b", text):
        raise ValueError("Invalid log")
    seeds = re.findall(r"(?m)^MODULE=test_cordic TB_SEED=(\d+)$", text)
    summaries = re.findall(r"TESTS=(\d+) PASS=\1 FAIL=0 SKIP=0", text)
    if seeds != ["0", "7", "42"] or summaries != ["3", "3", "3", "2"]:
        raise ValueError("Incomplete CI matrix")
    for marker in ("BOUNDARY PASS accepted=20 received=20 stalled=8", "FLUSH PASS discarded=15 new=1 latency=15",
                   "PASS cordic | 11 tests | 0 failed | 0 skipped"):
        if marker not in text:
            raise ValueError(f"Missing result: {marker}")
    fault = (ROOT / "logs/cordic.fault.log").read_text(encoding="utf-8")
    if f"AssertionError: {EXPECTED_FAULT}" not in fault or "TESTS=1 PASS=0 FAIL=1 SKIP=0" not in fault:
        raise ValueError("Missing intentional negative control")
    print(f"OK CORDIC: {len(files)} pinned source files, 9 upstream + 2 directed tests, one negative control")


if __name__ == "__main__":
    audit()
