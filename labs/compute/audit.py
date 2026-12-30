"""Offline audit of the RV32I teaching revision, baseline and negative control."""
from hashlib import sha256
from io import StringIO
import json
import re

from run import (BASELINE, EXPECTED, FAULT, LANES, META, OBSERVED, RESET, ROOT,
                 SEEDS, SHIFT, SUMMARY, check_xml, verified_sources)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def regression(text):
    for marker in ("Verilator 4.038", "LINT PASS rv32i_soc -Wall", "Python 3.11.13",
                   "ROM original=12 padding=1012 fill=ECALL"):
        require(text.count(marker) == 1, f"Missing or repeated {marker}")
    blocks = re.split(r"(?m)^TB_SEED=(\d+)\n", text)
    require(tuple(map(int, blocks[1::2])) == SEEDS, "Incomplete CI matrix")
    total = 0
    rows = []
    for seed, part in zip(SEEDS, blocks[2::2]):
        for marker in ("TESTS=3 PASS=3 FAIL=0 SKIP=0", "Icarus Verilog version 12.0",
                       "Initialized cocotb v2.0.1"):
            require(part.count(marker) == 1, f"Bad log at TB_SEED={seed}: {marker}")
        xml, = re.findall(r"<testsuites\b.*?</testsuites>", part, re.S)
        check_xml(StringIO(xml), seed)
        observed = re.findall(r"(?m)^LOCKSTEP words=(\d+) retired=(\d+) writes=(\d+) "
                              r"stores=(\d+) regs=32 dmem=1024$", part)
        require(tuple(int(row[0]) for row in observed) == (12, 40, 451), "Wrong program size")
        require(tuple(int(row[1]) for row in observed) == EXPECTED[seed], "Wrong retire counts")
        require(observed[0] == ("12", "67", "44", "1"), "Wrong Fibonacci trace")
        total += sum(int(row[1]) for row in observed)
        rows.extend(observed)
    require(total == 3997, f"Unexpected retirement total {total}")
    return rows


def audit():
    require(len(list(verified_sources())) == 13, "Incomplete source snapshot")
    require("Copyright (c) 2026 Tomer Harari" in read("vendor/rv32i/LICENSE"), "Missing MIT notice")
    require("seed: [0, 7, 42, 1234]" in read("vendor/rv32i/.github/workflows/ci.yml"), "Changed CI")
    paths = {"run.py", "setup.sh", "directed.sv", "source.json", "logs/rv32i.log",
             "logs/rv32i.upstream.log", "logs/rv32i.fault.log"}
    evidence = json.loads(read("evidence.json"))
    require(set(evidence) == paths, "Wrong evidence inventory")
    for name in paths:
        require(sha256((ROOT / name).read_bytes()).hexdigest() == evidence[name], f"Changed {name}")
    record, = json.loads(read("index.json"))
    for key in ("repo", "commit"):
        require(record[key] == META[key], f"Incorrect {key}")
    require(record["passed"] == 15 and record["id"] == "rv32i" and record["license"] == "MIT"
            and record["log"] == "logs/rv32i.log", "Wrong project metadata")
    for item in record["files"]:
        require((ROOT / item["path"]).is_file(), f"Missing file {item['path']}")
    good = read(record["log"])
    original = read("logs/rv32i.upstream.log")
    bad = read("logs/rv32i.fault.log")
    for text in (good, original, bad):
        require(text.startswith(f"{META['repo']} @ {META['commit']}\n"), "Wrong source")
        require(not re.search(r"(?i)\b(?:warning|error|critical|traceback|sorry|failed|fail)\b(?![= ]0)"
                              r"|DeprecationWarning", text.replace(SUMMARY, "")), "Unexpected diagnostic")
    require(regression(good) == regression(original), "Different upstream instruction counts")
    require("FATAL:" not in good + original and SUMMARY not in original, "Wrong regression status")
    for marker in (BASELINE, OBSERVED, "RESET valid=0 dmem_we=1 word=00000000"):
        require(original.count(marker) == 1 and marker not in good, f"Bad baseline: {marker}")
    for marker in (SHIFT, LANES, RESET, SUMMARY, "RESET valid=0 dmem_we=0 word=12345678",
                   "RETIRE pc=00000004 instr=4020d113 x2=fffffffe",
                   "RETIRE pc=00000008 instr=0020d193 x3=3ffffffe",
                   "STORE pc=00000004 addr=00000000 mask=0010 data=80808080",
                   "STORE pc=00000010 addr=00000000 mask=1100 data=ff80ff80",
                   "RETIRE pc=0000001c instr=00002303 x6=ff808078"):
        require(good.count(marker) == 1, f"Bad directed test: {marker}")
    require("rst_n && is_store" in good and "rst_n && is_store" not in original, "Wrong reset revision")
    require("RETIRE pc=00000004 instr=4020d113 x2=3ffffffe" in bad and "PASS" not in bad
            and bad.count("FATAL:") == 1 and re.search(r"FATAL: directed\.sv:\d+: " + re.escape(FAULT), bad)
            and bad.strip().endswith("DETECTED rv32i | " + FAULT), "Wrong fault signature")
    print("OK rv32i: 13 pinned files, lint, 12 CI tests (3997 retires), 3 SV checks, baseline and SRAI fault")


if __name__ == "__main__":
    audit()
