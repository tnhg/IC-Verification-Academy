"""Offline evidence checks for the three UVM reporting experiments."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SIM = ("xsim", "sim", "-sv_seed", "1", "-runall")
CMDS = (("xvlog", "-sv", "-L", "uvm", "exercise.sv"),
        ("xelab", "-timescale", "1ns/1ps", "-mt", "4", "-L", "uvm", "experiment", "-s", "sim"),
        SIM, (*SIM, "-testplusarg", "FAULT"))
NAMES = ("report-filter", "report-action", "report-catcher")
SUMMARY = "--- UVM Report Summary ---"
CATCH_SUMMARY = "--- UVM Report catcher Summary ---"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def prediction(name, fault):
    """Expected ordered evidence, user ID counts and optional quit counter."""
    n = int(fault)
    if name == "report-filter":
        steps = ["SAMPLE step=1 expected=11 actual=11 detail_count=0",
                 "UVM_INFO [DETAIL] match step=2",
                 "SAMPLE step=2 expected=22 actual=22 detail_count=1",
                 f"SAMPLE step=3 expected=33 actual={0x33 ^ n:02x} detail_count=1",
                 f"RESULT checked=3 matched={3-n} mismatched={n} detail_count=1"]
        ids = {"DETAIL": 1}
        if fault:
            steps.append("UVM_ERROR [FILTER_GUARD] comparison failed despite quiet DETAIL")
            ids["FILTER_GUARD"] = 1
        return steps, ids, None
    if name == "report-action":
        count = 3 - n
        steps = ["UVM_INFO [EVENT] display only",
                 "SAMPLE step=1 id_count=1 info_delta=1 quit=0 limit=0",
                 "SAMPLE step=2 id_count=2 info_delta=2 quit=0 limit=0",
                 f"SAMPLE step=3 id_count={count} info_delta={count} quit={1-n} limit=4",
                 f"RESULT id_count={count} info_delta={count} quit={1-n}"]
        ids = {"EVENT": count}
        if fault:
            steps.append("UVM_ERROR [ACTION_GUARD] third report did not reach COUNT")
            ids["ACTION_GUARD"] = 1
        return steps, ids, 1 - n
    require(name == "report-catcher", "Unknown experiment")
    steps = ["CATCH demote step=1 expected=3c actual=3d",
             "UVM_INFO [COMPARE] step=1 expected=3c actual=3d",
             "SAMPLE step=1 expected=3c actual=3d id_count=1 errors=0",
             "CATCH consume step=2 expected=44 actual=45",
             "SAMPLE step=2 expected=44 actual=45 id_count=1 errors=0"]
    if fault:
        steps.append("UVM_ERROR [COMPARE] step=3 expected=70 actual=71")
    steps += [f"SAMPLE step=3 expected=70 actual={0x70 ^ n:02x} id_count={1+n} errors={n}",
              f"RESULT demoted=1 caught=1 id_count={1+n} errors={n} quit={n}"]
    return steps, {"COMPARE": 1 + n}, n


def load_cases(path=ROOT / "cases.json"):
    cases = json.loads(path.read_text(encoding="utf-8"))
    require([c["id"] for c in cases] == list(NAMES), "Unexpected reporting cases")
    for case in cases:
        name = case["id"]
        require(case["lesson"] == "uvm-" + name, f"{name}: wrong lesson")
        require(case["file"] == f"src/{name}.sv" and case["log"] == f"logs/{name}.log"
                and case["faultLog"] == f"logs/{name}-fault.log", f"{name}: unexpected path")
        require(all(case[k].strip() for k in ("question", "title", "why")), f"{name}: incomplete text")
        require(len(set(case["options"])) == len(case["options"]) == 3
                and type(case["answer"]) is int and case["answer"] in range(3), f"{name}: invalid quiz")
        require(case["result"] == prediction(name, False)[0][-1], f"{name}: incorrect normal result")
    return cases


def header(case, source, fault):
    mode = "NEGATIVE_CONTROL" if fault else "NORMAL"
    return f"CASE {case['id']} {mode}\nSHA256 {hashlib.sha256(source).hexdigest()} {case['file']}\n"


def check(case, log, fault):
    name = case["id"]
    label = f"{name} {'fault' if fault else 'normal'}"
    require(log.startswith(header(case, (ROOT / case["file"]).read_bytes(), fault)),
            f"{label}: source or fault mode changed")
    cmds = (CMDS[0], CMDS[1], CMDS[2 + int(fault)])
    require(re.findall(r"^\$ (.*)$", log, re.M) == [" ".join(c) for c in cmds],
            f"{label}: commands or fault mode differ")
    require(not re.search(r"^(?:ERROR|FATAL|CRITICAL WARNING):", log, re.M | re.I),
            f"{label}: simulator error")
    for warning in re.findall(r"^WARNING:.*$", log, re.M):
        require("[XSIM 43-4468]" in warning and "xlnx_uvm_package.sv" in warning
                and "RANDC variable" in warning, f"{label}: unexpected warning")
    test = name.split("-")[1] + "_test"
    markers = ["Built simulation snapshot sim", "$ xsim ", "****** xsim v", "\nUVM-1.2\n",
               f"Running test {test}...", "\nSAMPLE step=1 ", "\nRESULT ", "[TEST_DONE] 'run'",
               SUMMARY, "$finish called at time"]
    positions = [log.find(s) for s in markers]
    require(all(log.count(s) == 1 for s in markers) and positions == sorted(positions),
            f"{label}: incomplete run or wrong version")
    expected, ids, quit_count = prediction(name, fault)
    observed = []
    for line in log.splitlines():
        if line.startswith(("SAMPLE ", "CATCH ", "RESULT ")):
            observed.append(line)
        msg = re.fullmatch(r"(UVM_\w+) .*: uvm_test_top (\[.*)", line)
        if msg:
            observed.append(f"{msg[1]} {msg[2]}")
    require(observed == expected, f"{label}: unexpected trace {observed!r}")
    for severity in ("WARNING", "ERROR", "FATAL"):
        count = int(fault and severity == "ERROR")
        totals = re.findall(rf"^UVM_{severity} *: *(\d+) *$", log, re.M)
        evidence = re.findall(rf"^UVM_{severity} (?! *:).*$", log, re.M)
        require(totals == [str(count)] and len(evidence) == count, f"{label}: UVM_{severity}")
    # Count user reports by ID. Keep UVM framework messages out of the exercise.
    summary = log.split(SUMMARY)[1]
    reports = re.findall(r"^\[([A-Z_]+)\]\s+(\d+) *$", summary, re.M)
    user = [(ident, int(count)) for ident, count in reports if ident not in ("TEST_DONE", "RNTST")]
    require(sorted(user) == sorted(ids.items()), f"{label}: wrong user ID totals {user!r}")
    info_total = re.findall(r"^UVM_INFO *: *(\d+)$", summary, re.M)
    all_counts = re.findall(r"^\[[^]]+\] +(\d+)$", summary, re.M)
    require(len(info_total) == 1 and sum(map(int, all_counts)) == int(info_total[0]) + int(fault),
            f"{label}: severity and ID totals disagree")
    quit_rows = re.findall(r"^Quit count *: *(\d+) of +(\d+)$", summary, re.M)
    expected_quit = [] if quit_count is None else [(str(quit_count), "4")]
    require(quit_rows == expected_quit, f"{label}: wrong quit threshold or count")
    catcher = name == "report-catcher"
    require(log.count(CATCH_SUMMARY) == int(catcher), f"{label}: catcher summary")
    stats = re.findall(r"^Number of (demoted|caught) UVM_(\w+) reports *: *(\d+)$", log, re.M)
    wanted = [(mode, level, str(int(level == "ERROR")))
              for mode in ("demoted", "caught") for level in ("FATAL", "ERROR", "WARNING")]
    require(stats == (wanted if catcher else []), f"{label}: incorrect catcher statistics")


def audit(case):
    for key in ("log", "faultLog"):
        check(case, (ROOT / case[key]).read_text(encoding="utf-8"), key == "faultLog")


def summary(case):
    return f"PASS {case['id']} {case['result']} negative_control=detected"


def main():
    cases = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?", default="all", choices=["all", *NAMES])
    args = parser.parse_args()
    for case in cases:
        if args.id in ("all", case["id"]):
            audit(case)
            print(summary(case), flush=True)


if __name__ == "__main__":
    main()
