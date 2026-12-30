"""Validate three field operations, the 1.2 legacy probe and both XSim runs per exercise."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("fld-compare", "fld-print", "fld-pack")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "field_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "field_lab", "-R", "-f", "test.args", "-sv_seed", "1")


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


# Rows are absolute candidate values, not cumulative field toggles.
VECTORS = (("none", 1, 2, 0xA5, 0x11), ("stamp", 1, 2, 0xA5, 0x22),
           ("address", 1, 5, 0xA5, 0x11), ("value", 1, 2, 0x5A, 0x11),
           ("write", 0, 2, 0xA5, 0x11))


def expected(key, fault):
    """Predict each projection from immutable input values. No parsed simulator values used."""
    omit_address = key == "fld-compare" and fault
    hide_address = key == "fld-print" and fault
    leak_stamp = key == "fld-pack" and fault

    def project(write, addr, value, stamp):
        compared = (write, value) if omit_address else (write, addr, value)
        rendered = f"tx: {{ write: 'h{write}  "
        if not hide_address:
            rendered += f"address: 'h{addr:x}  "
        rendered += f"value: 'h{value:x}  }}"
        packed = f"{write}{addr:03b}{value:08b}" + (f"{stamp:08b}" if leak_stamp else "")
        return compared, rendered, packed

    ref = project(*VECTORS[0][1:])
    rows = [f"FLD_BEGIN ns=0 case={key} fault={int(fault)}",
            "FLD_LEGACY ns=0 source=5a copied=5a equal=1 bits=8",
            "FLD_BASE ns=0 write=1 addr=2 value=a5 stamp=11",
            "FLD_PRINT ns=0 n=0 text=" + ref[1]]
    totals = [0, 0, 0]
    failures = []
    for n, (edit, write, addr, value, stamp) in enumerate(VECTORS, 1):
        candidate = project(write, addr, value, stamp)
        equal = [int(x == y) for x, y in zip(candidate, ref)]
        totals = [a + b for a, b in zip(totals, equal)]
        want = int((write, addr, value) == (1, 2, 0xA5))
        got = equal[IDS.index(key)]
        if got != want:
            failures.append(n)
        rows += [f"FLD_INPUT ns={n} n={n} edit={edit} write={write} addr={addr} value={value:02x} stamp={stamp:02x}",
                 f"FLD_PRINT ns={n} n={n} text={candidate[1]}",
                 f"FLD_VIEW ns={n} n={n} equal={equal[0]} text_equal={equal[1]} packed_equal={equal[2]} "
                 f"bits={len(candidate[2])} stream={candidate[2]}",
                 f"FLD_CHECK ns={n} n={n} want={want} got={got} bad={int(want != got)}"]
    require(failures == ([{"fld-compare": 3, "fld-print": 3, "fld-pack": 2}[key]] if fault else []),
            "Reference mismatch")
    rows.append(f"RESULT rows=5 equal={totals[0]} text_equal={totals[1]} packed_equal={totals[2]} "
                f"bits={len(ref[2])} mismatches={len(failures)} first={failures[0] if failures else 0} end_ns=5")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-field-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"fld-compare": 1, "fld-print": 0, "fld-pack": 2}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Vivado Simulator v2023.2", "Built simulation snapshot field_lab",
               "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v2023.2 ", "# xsim {field_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test field_test...", "\nFLD_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(156) @ {end_ns*1000}: uvm_test_top [FLD_CHECK] field policy disagrees for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:FLD_.*|RESULT .*)$", log, re.M)
    require(events == traces and "".join(row + ("\n\n" if row.startswith("FLD_PRINT ") else "\n") for row in traces[:-1]) in log,
            f"{label}: field values, printout, bitstream, equality or timing mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("FLD_CHECK")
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
