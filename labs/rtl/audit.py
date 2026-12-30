"""Offline evidence check, independent of WSL and installed simulation tools."""
import hashlib
import io
import json
from pathlib import Path
import re

from run import ROOT, SOURCES, verify_uart


# Each tuple records MyHDL test functions, of which RTL co-simulations,
# scenario headers, pytest configurations, and cocotb simulation testcases.
EXPECTED = {
    "uart": (2, 2, 4, 2, 4),
    "i2c": (9, 8, 41, 0, 0),
    "wishbone": (19, 16, 86, 0, 0),
    "lfsr": (15, 15, 21, 48, 48),
}


def require(valid, message):
    if not valid:
        raise ValueError(message)


def audit():
    courses = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    require(len(courses) == len(EXPECTED) and {x["id"] for x in courses} == set(EXPECTED), "Catalog mismatch")
    digests = json.loads((ROOT / "evidence.json").read_text())
    for rel, expected in digests.items():
        require(hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected, f"{rel} changed")
    for item in courses:
        name = item["id"]
        lock = SOURCES[name]
        require((item["repo"], item["commit"]) == (lock["repo"], lock["commit"]), f"{name} revision mismatch")
        for rel, expected in lock["files"].items():
            content = (ROOT / "vendor" / name / rel).read_bytes()
            require(hashlib.sha256(content).hexdigest() == expected, f"{name}/{rel} changed")
        require(all((ROOT / f["path"]).is_file() for f in item["files"]), f"{name} lesson links")
        text = (ROOT / item["log"]).read_text(encoding="utf-8")
        require(text.startswith(f"{lock['repo']} @ {lock['commit']}"), f"{name} log revision")
        require(not re.search(r"(?im)^(\s*error\b|\s*fatal:|traceback|.*warning:|FAIL )", text), f"{name} diagnostic")
        myhdl = re.findall(r"(?m)^PASS (test_\w+\.py) \((\d+) scenarios\)", text)
        sims = re.findall(r"(?m)^Captured (\w+\.lxt) \(([1-9]\d*) bytes\)", text)
        configs = re.findall(r"TESTS=(\d+) PASS=(\d+) FAIL=0 SKIP=0", text)
        expected_files = sorted(Path(x).name for x in lock["files"] if re.fullmatch(r"tb/test_\w+\.py", x))
        require(sorted(t[0] for t in myhdl) == expected_files, f"{name} missing test functions")
        require(all(n == passed for n, passed in configs), f"{name} simulator status")
        counts = (len(myhdl), len(sims), sum(int(n) for _, n in myhdl), len(configs), sum(int(n) for n, _ in configs))
        require(counts == EXPECTED[name], f"{name} count mismatch: {counts}")
        require(text.count("VVP clean exit 0") == counts[1], f"{name} unconfirmed child exit")
        if name == "wishbone":
            require("[master] Read data a:0x00010004 d:a5 5a c3 3c" in text, "Mux pattern missing")
        passed = counts[0] + counts[-1]
        require(item["passed"] == passed, f"{name} incorrect total")
        require(text.strip().endswith(f"PASS {name} | {passed} tests | 0 failed | 0 skipped"), f"{name} incomplete log")
        if name == "uart":
            verify_uart(text, io.StringIO())
        print(f"OK {name}: {passed} tests, {len(lock['files'])} upstream files")
    injected = (ROOT / "logs/mutation.log").read_text(encoding="utf-8")
    require(injected.count("TESTS=2 PASS=2 FAIL=0 SKIP=0") == 2, "Mutation control failure")
    require(injected.strip().endswith("DETECTED: UART payload mismatch #1: got 01, expected 00"),
            "UART mutation not detected")
    print("OK UART bit-flip negative control (excluded from test totals)")
    stress = (ROOT / "logs/stress.log").read_text(encoding="utf-8")
    require(re.findall(r"(?m)^PASS iteration (\d+)$", stress) == [str(i) for i in range(1, 51)],
            "Incomplete MUX stress run")
    require(stress.count("VVP clean exit 0") == 50, "VVP shutdown check failed")
    require(len(re.findall(r"(?m)^test_wb_mux_2\.lxt: [1-9]\d* bytes$", stress)) == 50, "Missing LXT")
    print("OK MUX repeated 50 times, VVP exit 0 with non-empty traces (excluded from test totals)")


if __name__ == "__main__":
    audit()
