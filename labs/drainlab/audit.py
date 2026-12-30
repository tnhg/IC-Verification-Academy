"""Check each step in the UVM drain path without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("drn-path", "drn-overlap", "drn-rearm")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "drn_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "drn_lab", "-R", "-f", "test.args", "-sv_seed", "1")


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
    """Model two leaf objections and one parent. No simultaneous stimulus and callback deadlines."""
    top = "uvm_test_top"
    if key == "drn-path":
        delays = {"B" if fault else "A": 8}
        requests = [(0, "A", 4, 0x35)]
        arrivals = [(10, 0x35)]
    elif key == "drn-overlap":
        delays = {"A": 8, "B": 4}
        if not fault:
            delays[top] = 4
        requests = [(0, "A", 4, 0x35), (1, "B", 7, 0x6c)]
        arrivals = [(9, 0x35), (14, 0x6c)]
    elif key == "drn-rearm":
        delays = {"A": 8}
        requests = [(0, "A", 4, 0x35), (9, top if fault else "A", 10, 0x6c)]
        arrivals = [(6, 0x35), (17, 0x6c)]
    else:
        raise ValueError("Unknown drain case")

    rows = [f"DRN_BEGIN ns=0 case={key} fault={int(fault)}"]
    rows.extend(f"DRN_CFG ns=0 at={k} delay_ns={v}" for k, v in delays.items())
    sent = compared = 0
    pending = []
    owners = {"A": 0, "B": 0, top: 0}
    # A drained child still contributes one parent count until its callback completes.
    active = set()
    deadline = {}
    for t in range(60):
        for start, owner, stop, data in requests:
            if t not in (start, stop):
                continue
            up = t == start
            if up:
                deadline.pop(owner, None)
                active.add(owner)
            elif owner == top:
                active.remove(owner)
            else:
                deadline[owner] = t + delays.get(owner, 0)
            owners[owner] = int(up)
            rows.append(f"DRN_EDGE ns={t} op={'raise' if up else 'drop'} at={owner} "
                        f"a={owners['A']} b={owners['B']} own={owners[top]} total={len(active)}")
            if up:
                pending.append(data)
                sent += 1
                rows.append(f"DRN_SEND ns={t} id={sent} data={data:02x} pending={len(pending)}")
        for when, data in arrivals:
            if t == when:
                want = pending.pop(0)
                compared += 1
                rows.append(f"DRN_CHECK ns={t} id={compared} expected={want:02x} "
                            f"actual={data:02x} pending={len(pending)}")
        for leaf in ("A", "B"):
            if deadline.get(leaf) != t:
                continue
            rows.append(f"DRN_ALL ns={t} at={leaf} from={leaf} parent_total={len(active)}")
            active.remove(leaf)
            if not active:
                deadline[top] = t + delays.get(top, 0)
                last_source = leaf
        if deadline.get(top) == t:
            rows.append(f"DRN_TOP ns={t} from={last_source} total=0 pending={len(pending)}")
            rows.append(f"RESULT sent={sent} compared={compared} pending={len(pending)} wrong=0 end_ns={t}")
            require(sent == len(requests) and len(pending) == int(fault), "Unusable exercise plan")
            return rows
    raise ValueError("Model did not reach check_phase")


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-drain-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"drn-path": 1, "drn-overlap": 2, "drn-rearm": 0}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot drn_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {drn_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test drain_test...", "\nDRN_BEGIN ", "\nDRN_TOP ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(108) @ {end_ns*1000}: uvm_test_top [DRAIN_CHECK] incomplete or incorrect responses for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:DRN_.*|RESULT .*)$", log, re.M)
    require(events == traces and "\n".join(traces[:-1]) + "\n" in log,
            f"{label}: timing, callbacks, ownership or data mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("DRAIN_CHECK")
    require(sorted(re.findall(r"^\[([^]]+)\]\s+(\d+)$", log, re.M)) == sorted((x, "1") for x in ids),
            f"{label}: report ID counts")
    actual = re.findall(r"^UVM_(?:WARNING|ERROR|FATAL) (?! *:).*$", log, re.M)
    require(actual == ([message] if fault else []), f"{label}: unexpected UVM error")
    info = re.findall(r"^UVM_INFO .*?reporter \[([^]]+)\]", log, re.M)
    require(info == ["UVM/RELNOTES", "RNTST", "UVM/COMP/NAMECHECK", "TEST_DONE", "UVM/REPORT/SERVER"],
            f"{label}: unexpected UVM information records")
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
    require(set(manifest) == {f"logs/{key}{variant}.log" for key in IDS for variant in ("", "-fault")},
            "Manifest must contain exactly three nominal/fault pairs")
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
