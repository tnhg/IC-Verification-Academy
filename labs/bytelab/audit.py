"""Check each step in the UVM byte path without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("byt-mask", "byt-field", "byt-repeat")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "byt_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "byt_lab", "-R", "-f", "test.args", "-sv_seed", "1")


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
    """Apply the lane mask to the independent hardware word and predict per RAL field."""
    beats = {
        "byt-mask": [(2, 0xC35A)],
        "byt-field": [(1, 0xD452), (2, 0x7B89), (3, 0x915E)],
        "byt-repeat": [(3, 0x1342)],
    }[key]
    whole = fault and key == "byt-field"
    toggle = key == "byt-repeat"
    q = mirror = 0xA63C
    predictions = errors = 0
    rows = [f"BYT_BEGIN ns=6 case={key} fault={int(fault)} whole={int(whole)} "
            f"toggle={int(toggle)} q={q:04x} mirror={mirror:04x}"]
    for number, (lanes, data) in enumerate(beats, 1):
        t = 5 + 10*number
        rows.append(f"BYT_PIN ns={t} id={number} lanes={lanes:02b} data={data:04x} old={q:04x}")
        # Hardware updates once per edge. Its byte mask is never taken from the adapter.
        mask = (0, 0x00FF, 0xFF00, 0xFFFF)[lanes]
        write = data ^ (q & 0xFF00) if toggle else data
        q = (q & ~mask) | (write & mask)
        be = 1 if fault and key == "byt-mask" else lanes
        reports = 2 if fault and toggle else 1
        for _ in range(reports):
            rows.append(f"BYT_MAP ns={t} be={be:02b} data={data:04x}")
            if whole:
                # One 16-bit field at bit 0. The field tests only its first byte's enable.
                if be & 1:
                    mirror = data
            else:
                lo = data & 255 if be & 1 else mirror & 255
                hi = mirror >> 8
                if be & 2:
                    hi = hi ^ (data >> 8) if toggle else data >> 8
                mirror = (hi << 8) | lo
            predictions += 1
            rows.append(f"BYT_PRED ns={t} n={predictions} data={data:04x} mirror={mirror:04x}")
        bad = int(q != mirror or reports != 1)
        errors += bad
        rows.append(f"BYT_CHECK ns={t+1} id={number} q={q:04x} mirror={mirror:04x} "
                    f"reports={reports} bad={bad}")
    require(bool(errors) == bool(fault), "Unusable exercise plan")
    rows.append(f"RESULT writes={len(beats)} predictions={predictions} errors={errors} end_ns={t+1}")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-byte-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"byt-mask": 1, "byt-field": 2, "byt-repeat": 0}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot byt_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {byt_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test byte_test...", "\nBYT_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(194) @ {end_ns*1000}: uvm_test_top [BYTE_CHECK] prediction mismatch for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:BYT_.*|RESULT .*)$", log, re.M)
    require(events == traces and "\n".join(traces[:-1]) + "\n" in log,
            f"{label}: timing, byte enables, register or prediction mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("BYTE_CHECK")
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
