"""Check the archived RR runs, including the two distinct failure signatures."""
from datetime import datetime
import json
import re

from run import (ROOT, SOURCE, PASS, DETECTED, MATRIX, MUTANT_CASE, COMPILE,
                 header, sources, sha, require, check_make, simulation_lines, probe_lines)


def verify_transcript(text, fault):
    rows = text.splitlines()
    require(datetime.fromisoformat(rows[0]).tzinfo is not None, "Missing time zone")
    preamble = list(header(sources(fault), fault)) + ["$ make test"]
    start = len(preamble) + 1
    require(rows[1:start] == preamble, "Invalid source, revision, mode or invocation")
    end = rows.index("EXIT 0", start)
    check_make(rows[start:end])
    require(re.fullmatch(r"Evidence: artifacts/\d{8}T\d{6}\.\d{6}Z/summary\.json", rows[end-1]),
            "Missing upstream JSON reference")
    expected = ["EXIT 0", "Icarus Verilog version 11.0 (stable) ()",
                "Icarus Verilog runtime version 11.0 (stable) ()"]
    for name, width, seed in MATRIX + [(MUTANT_CASE, 4, 17)]:
        if name == MUTANT_CASE:
            expected.append("UPSTREAM NEGATIVE: one intentional STARVATION failure follows.")
        expected.append(f"{name} EXIT {int(name == MUTANT_CASE)}")
        expected.extend(simulation_lines(name, width, seed))
    expected += ["$ " + " ".join(COMPILE), "EXIT 0", "$ vvp probe.vvp",
                 *probe_lines(fault), f"EXIT {int(fault)}", DETECTED if fault else PASS]
    require(rows[end:] == expected, "Run matrix, probe, exit code or failure signature mismatch")


def archives():
    files = {"source.json", "run.py", "rr_probe.sv", "logs/rr.log", "logs/rr.fault.log"}
    evidence = json.loads((ROOT / "evidence.json").read_bytes())
    require(set(evidence) == files, "Incomplete evidence manifest")
    for rel, digest in evidence.items():
        require(sha((ROOT / rel).read_bytes()) == digest, "Changed evidence: " + rel)
    require(len(SOURCE["files"]) == 47, "Incomplete upstream snapshot")
    for fault, filename in [(False, "rr.log"), (True, "rr.fault.log")]:
        verify_transcript((ROOT / "logs" / filename).read_text(encoding="utf-8"), fault)


def audit():
    archives()
    item, = json.loads((ROOT / "index.json").read_bytes())
    expected = dict(id="rr", license="MIT", repo=SOURCE["repo"], commit=SOURCE["commit"],
                    command="python labs/arbitration/run.py rr", passed=18, log="logs/rr.log")
    for key, value in expected.items():
        require(item[key] == value, "Index mismatch: " + key)
    for entry in item["files"]:
        path = (ROOT / entry["path"]).resolve()
        require(ROOT in path.parents and path.is_file(), "Missing source: " + entry["path"])
    print("OK RR: 47 pinned files, 15 upstream configurations + 3 checks, starvation and sparse grant detected")


if __name__ == "__main__":
    audit()
