"""Replay the UVM baseline and validate each directed normal and fault trace."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
UVM = ROOT.parent / "uvm"
PROJECT = UVM / "bridge"
DUT = "axi_to_apb_bridge.v"
BASELINE = UVM / "logs/bridge.log"
SOURCES = {
    DUT: PROJECT / "rtl" / DUT,
    "axi_lite_if.sv": PROJECT / "tb/if/axi_lite_if.sv",
    "apb_if.sv": PROJECT / "tb/if/apb_if.sv",
    "tb.sv": ROOT / "tb.sv",
    "lab_probe.sv": UVM / "checks/bridge.sv",
}
COMMANDS = (
    ("xvlog", "-sv", *SOURCES),
    ("xelab", "-timescale", "1ns/1ps", "-mt", "off", "tb_top", "lab_probe", "-s", "sim"),
    ("xsim", "sim", "-sv_seed", "1", "-runall", "-f", "request.args"),
)
TRACE = re.compile(r"BRIDGE_TRACE n=(\d+) write=([01]) addr=([0-9a-f]{8}) wait=([0-8]) err=([01])")
IDS = {"close-r0", "close-r2", "close-r4", "close-r8", "close-w0", "close-w3", "close-w4"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_cases(path=ROOT / "cases.json"):
    cases = json.loads(path.read_text(encoding="utf-8"))
    require(len(cases) == len(IDS) and {c["id"] for c in cases} == IDS, "Unexpected cases")
    require(len({c["addr"] for c in cases}) == len(cases), "Addresses must identify unique runs")
    for c in cases:
        name = c["id"]
        require(all(type(c[k]) is int for k in ("write", "err", "wait"))
                and c["write"] == int("-w" in name) and c["err"] == 1
                and c["wait"] == int(name[-1]), f"{name}: bad stimulus")
        require(re.fullmatch(r"[0-9a-f]{8}", c["addr"]) and int(c["addr"], 16) % 4 == 0,
                f"{name}: bad address")
        require(c["log"] == f"labs/closure/logs/{name}.log" and c["source"] == "labs/closure/tb.sv"
                and c["faultLog"] == f"labs/closure/logs/{name}-fault.log", f"{name}: bad path")
        require(all(c[k].strip() for k in ("title", "summary", "tip", "explanation")),
                f"{name}: incomplete case")
    return cases


def cell(trace):
    match = TRACE.fullmatch(trace)
    require(match, f"Malformed sample {trace}")
    n, wr, addr, waits, err = match.groups()
    require(int(addr, 16) % 4 == 0 and int(n) > 0, f"Invalid trace {trace}")
    return int(wr), int(err), 0 if waits == "0" else 1 if int(waits) <= 3 else 2


def baseline():
    log = BASELINE.read_text(encoding="utf-8")
    commit = (PROJECT / "commit").read_text(encoding="ascii").strip()
    require(log.startswith(f"project=bridge commit={commit}\n"), "Different baseline project")
    for name, path in SOURCES.items():
        if name == "tb.sv":
            continue
        original = name if name == "lab_probe.sv" else path.relative_to(PROJECT).as_posix()
        require(f"\n{sha256(path.read_bytes()).hexdigest()} {original}\n" in log,
                f"{name} differs from the UVM baseline")
    require(log.count("BRIDGE_CHECK n=34 writes=14 err=2 waits=90 pending=0") == 1
            and "TOTAL VERIFICATION FAILURES : 0" in log and "PASS ALL" in log,
            "Missing UVM bridge result")
    for severity in ("WARNING", "ERROR", "FATAL"):
        require(re.findall(rf"^UVM_{severity} *: *(\d+)$", log, re.M) == ["0"], severity)
    lines = re.findall(r"^BRIDGE_TRACE.*$", log, re.M)
    matches = re.findall(r"\[SCB_MATCH\] (READ|WRITE) PASS: Addr=0x([0-9a-f]{8})", log)
    require(len(lines) == len(matches) == 34, "Expected 34 baseline samples and matches")
    histogram = Counter(cell(line) for line in lines)
    waits = 0
    for number, (line, scb) in enumerate(zip(lines, matches), 1):
        n, wr, addr, delay, _ = TRACE.fullmatch(line).groups()
        require(int(n) == number and scb == (("READ", "WRITE")[int(wr)], addr),
                f"Baseline mismatch at sample {number}")
        waits += int(delay)
    counts = [histogram[w, e, b] for w in range(2) for e in range(2) for b in range(3)]
    require(counts == [6, 8, 5, 0, 1, 0, 4, 5, 4, 1, 0, 0] and waits == 90,
            f"Baseline changed, reassess coverage: {counts}")
    return histogram


def inputs(fault):
    data = {name: path.read_bytes() for name, path in SOURCES.items()}
    if fault:
        before = b"RESP_SLVERR = 2'b10;"
        require(data[DUT].count(before) == 1, "Fault site moved")
        data[DUT] = data[DUT].replace(before, b"RESP_SLVERR = 2'b00;")
    return data


def arguments(case):
    return (f"-testplusarg WRITE={case['write']}\n-testplusarg STALLS={case['wait']}\n"
            f"-testplusarg ADDRESS={case['addr']}\n")


def header(case, fault, data):
    mode = "FAULT RESP_SLVERR=00" if fault else "ORIGINAL"
    hashes = "".join(f"SHA256 {sha256(blob).hexdigest()} {f}\n" for f, blob in data.items())
    return f"CASE {case['id']} {mode}\n{hashes}request.args\n{arguments(case)}"


def expected(case, fault):
    wr, addr, waits = case["write"], case["addr"], case["wait"]
    payload = (0xa5c30000 ^ int(addr, 16)) if wr else 0xdeadbeef
    complete = 145 + 10 * waits
    resp = "00" if fault else "10"
    rows = [f"REQUEST ns=125 write={wr} addr={addr}", f"SETUP ns=135 write={wr} addr={addr}"]
    rows += [f"WAIT ns={145 + 10 * i} n={i+1} ready=0" for i in range(waits)]
    rows += [f"COMPLETE ns={complete} data={payload:08x} ready=1 pslverr=1",
             f"RESPONSE ns={complete+5} write={wr} resp={resp}"]
    if fault:
        rows += ["Fatal: PROBE_FAIL response mapping",
                 f"BRIDGE_CHECK n=0 writes=0 err=1 waits={waits} pending=1"]
    else:
        rows += [f"HOLD ns={complete+10} resp=10 ready=0",
                 f"HOLD ns={complete+20} resp=10 ready=0",
                 f"BRIDGE_TRACE n=1 write={wr} addr={addr} wait={waits} err=1",
                 f"RESULT waits={waits} holds=2 resp=10 idle=1",
                 f"BRIDGE_CHECK n=1 writes={wr} err=1 waits={waits} pending=0"]
    return rows


def check(case, log, fault):
    name = case["id"]
    require(log.startswith(header(case, fault, inputs(fault))), f"{name}: source or request changed")
    require(re.findall(r"^\$ (.*)$", log, re.M) == [" ".join(c) for c in COMMANDS],
            f"{name}: missing command")
    require("Built simulation snapshot sim" in log and "****** xsim v" in log,
            f"{name}: missing snapshot or XSim banner")
    require("# xsim {sim} " + arguments(case).replace("\n", " ") in log, f"{name}: wrong XSim args")
    require(not re.search(r"^(?:(?:CRITICAL )?WARNING|ERROR):|DIRECTED_FAIL", log, re.M | re.I),
            f"{name}: simulator or testbench error")
    observed = re.findall(r"^(?:REQUEST|SETUP|WAIT|COMPLETE|RESPONSE|HOLD|RESULT|BRIDGE_TRACE|"
                          r"BRIDGE_CHECK|Fatal:) .*$", log, re.M | re.I)
    require(observed == expected(case, fault), f"{name}: unexpected observations {observed!r}")
    finish_time = (155 if fault else 195) + 10 * case["wait"]
    require(log.count("$finish called at time") == 1 and
            f"$finish called at time : {finish_time} ns" in log, f"{name}: wrong end time")
    if fault:
        require("Scope: lab_probe" in log and log.count("PROBE_FAIL") == 1,
                f"{name}: did not stop in the passive checker")
        return None
    require("PROBE_FAIL" not in log and log.index("\nBRIDGE_TRACE ") < log.index("$finish called"),
            f"{name}: missing checked sample")
    return next(line for line in observed if line.startswith("BRIDGE_TRACE "))


def audit(case, fault=False):
    path = ROOT / "logs" / (case["id"] + ("-fault.log" if fault else ".log"))
    return check(case, path.read_text(encoding="utf-8"), fault)


def coverage(histogram, traces):
    cells = {name: cell(line) for name, line in traces.items()}
    covered = set(histogram)
    merged = covered | set(cells.values())
    require(len(covered) == 8 and len(merged) == 12, "Not all twelve cells have evidence")
    for count in range(1, len(cells) + 1):
        choices = [names for names in combinations(cells, count)
                   if covered | {cells[name] for name in names} == merged]
        if choices:
            require(count == 4 and len(choices) == 2, f"Unexpected minimum sets {choices}")
            return choices
    raise ValueError("No closure set")


def main():
    cases = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", default="all", nargs="?", choices=["all", *sorted(IDS)])
    args = parser.parse_args()
    hist = baseline()
    traces = {}
    for c in cases:
        if args.id in ("all", c["id"]):
            traces[c["id"]] = audit(c)
            audit(c, True)
            print("PASS", c["id"], "normal + negative control")
    if args.id == "all":
        choices = coverage(hist, traces)
        print("BASELINE 34 samples 8/12 cells | WITH DIRECTED TESTS 12/12 cells")
        for names in choices:
            print("MINIMUM", *names)


if __name__ == "__main__":
    main()
