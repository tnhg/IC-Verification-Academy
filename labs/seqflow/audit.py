"""Validate the normal and fault XSim transcripts for each UVM sequence exercise."""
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
LESSONS = {"seq-arb": "uvm-seq-arb", "seq-done": "uvm-item-done", "seq-id": "uvm-seq-id"}
ERROR = {
    "seq-arb": r"\[ARB_ORDER\] higher priority did not win first",
    "seq-done": r"\[EARLY_DONE\] finish_item returned before pin acceptance",
    "seq-id": r"\[RESPONSE_ID\] arrival order was mistaken for request order",
}
END_NS = {"seq-arb": 12, "seq-done": 40, "seq-id": 8}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def expected(name, fault):
    """Derive the expected timestamps, order and data independently of stdout."""
    if name == "seq-arb":
        waiting = [(1, 10), (2, 90)]
        order = sorted(waiting, key=lambda r: r[0] if fault else -r[1])
        rows = ["POLICY FIFO" if fault else "POLICY STRICT_FIFO"]
        rows += [f"REQUEST ns={t} rank={rank}" for t, rank in waiting]
        for t, (_, rank) in enumerate(order, 10):
            rows += [f"GRANT ns={t} rank={rank}", f"TAKE ns={t} rank={rank}"]
        rows.append(f"RESULT first={order[0][1]} second={order[1][1]} end_ns=12")
        return rows
    if name == "seq-done":
        valid, ready = 10, 30
        sample = next(t for t in range(5, 100, 10) if t >= max(valid, ready))
        complete = valid if fault else sample + 5
        accepted = int(complete >= sample)
        rows = [f"DRIVE ns={valid} data=5a"]
        rows += [f"STALL ns={t}" for t in range(15, sample, 10)]
        rows.append(f"ACCEPT ns={sample} data=5a")
        rows.insert(1 if fault else len(rows), f"RETURN ns={complete} accepted={accepted}")
        rows.append(f"RESULT finish_ns={complete} accept_ns={sample} seen_at_return={accepted}")
        return rows
    require(name == "seq-id", "Unknown case")
    rows = ["TAKE ns=0 id=11", "TAKE ns=1 id=22", "SEND ns=5 id=22 data=a2"]
    if fault:
        rows.append("READ ns=5 id=22 data=a2")
    rows += ["SEND ns=8 id=11 data=a1", "READ ns=8 id=11 data=a1"]
    if not fault:
        rows.append("READ ns=8 id=22 data=a2")
    rows.append("RESULT first=22/a2 second=11/a1 end_ns=8" if fault else
                "RESULT first=11/a1 second=22/a2 end_ns=8")
    return rows


def load_cases(path=ROOT / "cases.json"):
    cases = json.loads(path.read_text(encoding="utf-8"))
    require([c["id"] for c in cases] == list(LESSONS), "Unexpected case ids or order")
    for case in cases:
        name = case["id"]
        require(case["lesson"] == LESSONS[name], f"{name}: wrong lesson")
        require(case["file"] == f"src/{name}.sv" and case["log"] == f"logs/{name}.log"
                and case["faultLog"] == f"logs/{name}-fault.log",
                f"{name}: unexpected path")
        require(all(isinstance(case[key], str) and case[key].strip()
                    for key in ("question", "title", "why")), f"{name}: incomplete explanation")
        require(len(set(case["options"])) == len(case["options"]) == 3
                and type(case["answer"]) is int and case["answer"] in range(3), f"{name}: invalid quiz")
        require(case["result"] == expected(name, False)[-1], f"{name}: unexpected normal result")
    return cases


def header(case, source, fault):
    mode = "NEGATIVE_CONTROL" if fault else "NORMAL"
    return f"CASE {case['id']} {mode}\nSHA256 {hashlib.sha256(source).hexdigest()} {case['file']}\n"


def check(case, log, fault):
    name = case["id"]
    label = f"{name} {'fault' if fault else 'normal'}"
    require(log.startswith(header(case, (ROOT / case["file"]).read_bytes(), fault)),
            f"{label}: source or control mode differs from archive")
    commands = [CMDS[0], CMDS[1], CMDS[2 + int(fault)]]
    require(re.findall(r"^\$ (.*)$", log, re.M) == [" ".join(c) for c in commands],
            f"{label}: missing command or wrong plusarg")
    require(not re.search(r"^(?:ERROR|FATAL|CRITICAL WARNING):", log, re.M | re.I),
            f"{label}: tool error")
    for warning in re.findall(r"^WARNING:.*$", log, re.M):
        require("[XSIM 43-4468]" in warning and "xlnx_uvm_package.sv" in warning
                and "RANDC variable" in warning, f"{label}: unreviewed {warning}")
    test = name.split("-")[1] + "_test"
    markers = ["Built simulation snapshot sim", "$ xsim ", "****** xsim v", "\nUVM-1.2\n",
               f"Running test {test}...", "\nRESULT ", "[TEST_DONE] 'run'",
               "--- UVM Report Summary ---", "$finish called at time"]
    positions = [log.find(s) for s in markers]
    require(all(log.count(s) == 1 for s in markers) and positions == sorted(positions),
            f"{label}: incomplete or duplicated XSim/UVM run")
    evidence = re.findall(r"^(?:TAKE|GRANT|POLICY|REQUEST|DRIVE|ACCEPT|STALL|RETURN|READ|SEND|RESULT) .*$",
                          log, re.M)
    require(evidence == expected(name, fault), f"{label}: wrong observations {evidence!r}")
    for severity in ("WARNING", "ERROR", "FATAL"):
        count = int(fault and severity == "ERROR")
        totals = re.findall(rf"^UVM_{severity} *: *(\d+) *$", log, re.M)
        lines = re.findall(rf"^UVM_{severity} (?! *:).*$", log, re.M)
        require(totals == [str(count)] and len(lines) == count, f"{label}: wrong UVM_{severity}")
        if count:
            require(re.search(ERROR[name] + r"\s*$", lines[0]), f"{label}: wrong control failure")
            require(log.index("\nRESULT ") < log.index(lines[0]) < log.index("[TEST_DONE] 'run'"),
                    f"{label}: unexpected time of failure")
            require(f"@ {1000 * END_NS[name]}: uvm_test_top " in lines[0], f"{label}: severity timestamp")
    require("WATCHDOG" not in log and f"$finish called at time : {END_NS[name]} ns" in log,
            f"{label}: watchdog or wrong simulation duration")
    launch = re.findall(r"^# xsim .*?$", log, re.M)
    require(len(launch) == 1 and ("-testplusarg FAULT" in launch[0]) == fault,
            f"{label}: wrong XSim runtime mode")


def audit(case):
    for fault in (False, True):
        suffix = "-fault.log" if fault else ".log"
        log = ROOT / "logs" / (case["id"] + suffix)
        check(case, log.read_text(encoding="utf-8"), fault)


def summary(case):
    return f"PASS {case['id']} {case['result']} negative_control=detected"


def main():
    cases = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?", default="all", choices=["all", *LESSONS])
    args = parser.parse_args()
    for case in cases:
        if args.id in ("all", case["id"]):
            audit(case)
            print(summary(case), flush=True)


if __name__ == "__main__":
    main()
