"""Check each step in the UVM factory path without running the simulator."""
from pathlib import Path
from fnmatch import fnmatchcase
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("fac-type", "fac-path", "fac-order")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "fac_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "fac_lab", "-R", "-f", "test.args", "-sv_seed", "1")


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
    """Only the four compatible classes and exact/trailing-star rules used in this bench."""
    root, bank = "uvm_test_top", "uvm_test_top.env_h"
    rows = [f"FAC_BEGIN ns=0 case={key} fault={int(fault)} env={bank} requested=and_tester"]
    default, rules, made = "and_tester", [], {}

    def create(site, direct=False):
        path = (root if site == "ctrl" else bank) + "." + site
        selected = "and_tester" if direct else next(
            (target for pattern, target in rules if fnmatchcase(path, pattern)), default)
        made[site] = selected
        rows.append(f"FAC_CREATE ns=0 via={'new' if direct else 'factory'} path={path} actual={selected}")

    if key == "fac-type":
        create("ctrl")
        instances = []
    elif key == "fac-path":
        instances = [("env.left" if fault else "env_h.left", "mul_tester")]
    elif key == "fac-order":
        instances = [("env_h.left", "mul_tester"), ("env_h.*", "xor_tester")]
        if fault:
            instances.reverse()
    else:
        raise ValueError("Unknown factory case")
    default = "add_tester"
    rows.append(f"FAC_RULE ns=0 kind=type target={default}")
    for rel, target in instances:
        rules.append((root + "." + rel, target))
        rows.append(f"FAC_RULE ns=0 kind=inst parent={root} rel={rel} target={target}")
    if "ctrl" not in made:
        create("ctrl")
    create("left", direct=fault and key == "fac-type")
    create("right")
    values = {"and_tester": 6 & 3, "add_tester": 6 + 3, "mul_tester": 6 * 3, "xor_tester": 6 ^ 3}
    results = {site: values[typ] for site, typ in made.items()}
    for step, (site, value) in enumerate(results.items(), 1):
        rows.append(f"FAC_CALL ns={5*step} site={site} a=6 b=3 y={value}")
    rows.append("RESULT ctrl={ctrl} left={left} right={right} end_ns=15".format(**results))
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-fac-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"fac-type": 1, "fac-path": 2, "fac-order": 0}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot fac_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {fac_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test factory_test...", "\nFAC_BEGIN ", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(128) @ {end_ns*1000}: uvm_test_top [FAC_CHECK] unexpected operation for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [TEST_DONE]", f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:FAC_.*|RESULT .*)$", log, re.M)
    # XSim prints this informational diagnostic between build_phase and run_phase.
    split = re.split(r"(?m)^UVM_INFO <uvm>/xlnx_uvm_package\.sv\(\d+\) @ 0: reporter "
                     r"\[UVM/COMP/NAMECHECK\] This implementation of the component name checks "
                     r"requires DPI to be enabled\n", log)
    require(events == traces and len(split)==2 and split[0].endswith("\n".join(traces[:-4]) + "\n")
            and split[1].startswith("\n".join(traces[-4:]) + "\n"),
            f"{label}: wrong factory rules, creations, calls or phase order")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("FAC_CHECK")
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
