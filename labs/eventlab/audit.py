"""Check each step in the UVM event path without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("evt-slice", "evt-data", "evt-reset")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "evt_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "evt_lab", "-R", "-f", "test.args", "-sv_seed", "1")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    return {name: (ROOT/"src"/name).read_bytes() for name in FILES}


def header():
    return "".join(f"SOURCE src/{name} SHA256 {sha(data)}\n" for name, data in sources().items())


def plusargs(key, fault):
    return "-testplusarg CASE=" + key + "\n" + ("-testplusarg FAULT\n" if fault else "")


def expected(key, fault):
    """Independent schedule: producer pulses, waiter arm time and late consumption."""
    rows = [f"EVT_BEGIN ns=0 case={key} fault={int(fault)}"]
    issued, read = [], []
    wakes = overdue = 0

    def pulse(ns, byte):
        issued.append(byte)
        rows.append(f"EVT_PULSE ns={ns} n={len(issued)} data={byte}")

    def sample(ns, byte):
        read.append(byte)
        rows.append(f"EVT_READ ns={ns} n={len(read)} data={byte}")

    def wake(ns):
        nonlocal wakes
        wakes += 1
        rows.append(f"EVT_WAKE ns={ns} n={wakes}")
        sample(ns+1, issued[-1])

    pulse(5, "a5")
    if key == "evt-slice":
        api = "wait_trigger" if fault else "wait_ptrigger"
        rows.append(f"EVT_WAIT ns=5 api={api}")
        if not fault:
            wake(5)
        overdue = int(wakes == 0)
        rows.append(f"EVT_DEADLINE ns=9 overdue={overdue}")
        pulse(15, "3c")
        if fault:
            wake(15)
        end = 17 if fault else 16
    elif key == "evt-data":
        rows.append(f"EVT_STORE ns=5 depth={0 if fault else 1} latest=a5")
        pulse(15, "3c")
        rows.append(f"EVT_STORE ns=15 depth={0 if fault else 2} latest=3c")
        api = "get_trigger_data" if fault else "pop_front"
        for index in range(2):
            rows.append(f"EVT_FETCH ns={20+index} api={api}")
            sample(20+index, issued[-1] if fault else issued[index])
        end = 22
    elif key == "evt-reset":
        rows.append("EVT_STATE ns=8 on=1")
        rows.append(f"EVT_ARM ns=8 reset={int(not fault)} on={int(fault)} has_data=1")
        rows.append("EVT_WAIT ns=10 api=wait_on")
        if fault:
            wake(10)
        pulse(15, "3c")
        if not fault:
            wake(15)
        end = 16 if fault else 17
    else:
        raise ValueError("Unknown event schedule")
    rows.append(f"RESULT pulses={len(issued)} wakes={wakes} reads={len(read)} "
                f"first={read[0]} last={read[-1]} overdue={overdue} end_ns={end}")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-event-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] in range(3), f"{key}: quiz")
        require(case["result"] == expected(key, False)[-1], f"{key}: wrong nominal result")
        require(case["faultResult"] == expected(key, True)[-1], f"{key}: wrong fault result")
    return items


def check(key, fault, log):
    label = key + (" fault" if fault else " normal")
    require(log.startswith(header() + "$ xvlog "), f"{label}: source hashes")
    require(re.findall(r"^\$ (.+)$", log, re.M) == [" ".join(cmd) for cmd in (*BUILD_CMDS, SIM)],
            f"{label}: commands")
    require(re.findall(r"^EXIT.*$", log, re.M) == ["EXIT 0"]*3 and log.endswith("EXIT 0\n"),
            f"{label}: exit status")
    require(not re.search(r"(?mi)^(?:ERROR|FATAL|CRITICAL WARNING):|WATCHDOG|UNKNOWN_DATA", log),
            f"{label}: simulator failure")
    traces = expected(key, fault)
    warnings = re.findall(r"^WARNING:.*$", log, re.M)
    require(len(warnings) == 1 and "[XSIM 43-4468]" in warnings[0]
            and "xlnx_uvm_package.sv" in warnings[0] and "RANDC variable" in warnings[0],
            f"{label}: simulator diagnostics")
    end_ns = int(traces[-1].split("end_ns=")[-1])
    args = plusargs(key, fault)
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot evt_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {evt_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test event_test...", "\nEVT_BEGIN ", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(88) @ {end_ns*1000}: uvm_test_top [EVT_CHECK] unexpected timing or payload for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [TEST_DONE]", f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:EVT_.*|RESULT .*)$", log, re.M)
    require(events == traces, f"{label}: wrong event sequence, payload or time")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("EVT_CHECK")
    require(sorted(re.findall(r"^\[([^]]+)\]\s+(\d+)$", log, re.M)) == sorted((x, "1") for x in ids),
            f"{label}: report ID counts")
    actual = re.findall(r"^UVM_(?:WARNING|ERROR|FATAL) (?! *:).*$", log, re.M)
    require(actual == ([message] if fault else []), f"{label}: unexpected UVM error")
    return traces


def pair(case, records, archived=False):
    for fault in (False, True):
        rows = check(case["id"], fault, records[int(fault)])
        if archived:
            require(case["faultResult" if fault else "result"] == rows[-1], "Update archived result after review")
    require(records[0].split("\ntest.args\n")[0] == records[1].split("\ntest.args\n")[0], "Mixed builds")


def summary(case):
    return f"PASS {case['id']} {case['result']} negative_control=detected"


def audit(case):
    logs = [(ROOT/case[k]).read_bytes() for k in ("log", "faultLog")]
    manifest = json.loads((ROOT/"evidence.json").read_bytes())
    for name, data in zip(("log", "faultLog"), logs):
        require(manifest.get(case[name]) == sha(data), f"Changed log {case[name]}")
    pair(case, [data.decode("utf8") for data in logs], archived=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("id", nargs="?", choices=["all", *IDS], default="all")
    args = parser.parse_args()
    for item in load_cases():
        if args.id in ("all", item["id"]):
            audit(item)
            print(summary(item))
