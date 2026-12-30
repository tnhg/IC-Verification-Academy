"""Audit the three RAM transcripts, including the original compiler diagnostic."""
from datetime import datetime
import json

from run import ROOT, SOURCE, STATUS, LOGS, sources, sha, header, commands


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_transcript(text, mode):
    lines = text.splitlines()
    preamble = list(header(mode, sources(mode)))
    check(lines[:len(preamble)] == preamble, "Incorrect mode, revision or source digest")
    stamp = datetime.fromisoformat(lines[len(preamble)])
    check(stamp.tzinfo is not None, "Missing time zone")
    expected = ["Icarus Verilog version 11.0 (stable) ()"]
    for cmd, output, status in commands(mode):
        expected.extend(["$ " + " ".join(cmd), *output, f"EXIT {status}"])
    expected.append(STATUS[mode])
    check(lines[len(preamble)+1:] == expected, "Unexpected output or incomplete execution: " + mode)


def archives():
    evidence = json.loads((ROOT / "evidence.json").read_bytes())
    files = {"source.json", "ram_check.sv", "run.py", *("logs/" + x for x in LOGS.values())}
    check(set(evidence) == files, "Incomplete evidence manifest")
    for rel, digest in evidence.items():
        check(sha((ROOT / rel).read_bytes()) == digest, "Changed evidence: " + rel)
    check(len(sources("upstream")) == 8, "Incomplete upstream snapshot")
    for mode, filename in LOGS.items():
        verify_transcript((ROOT / "logs" / filename).read_text(encoding="utf-8"), mode)


def audit():
    archives()
    row, = json.loads((ROOT / "index.json").read_bytes())
    for key, value in dict(id="ram", license="MIT", repo=SOURCE["repo"], commit=SOURCE["commit"],
                           command="python labs/peripheral/run.py ram", passed=3,
                           log="logs/ram.log").items():
        check(row[key] == value, "Index mismatch: " + key)
    for item in row["files"]:
        path = (ROOT / item["path"]).resolve()
        check(ROOT in path.parents and path.is_file(), "Missing source: " + item["path"])
    print("OK RAM: upstream CI, 640 enable/address combinations, alias 4 -> 0 detected")


if __name__ == "__main__":
    audit()
