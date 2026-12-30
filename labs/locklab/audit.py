"""Check each step in the UVM sequencer lock path without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("lck-pair", "lck-child", "lck-grab")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "lck_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "lck_lab", "-R", "-f", "test.args", "-sv_seed", "1")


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
    """One unblocked request per falling edge, pins checked on and after the next rising edge."""
    child = key == "lck-child"
    pair_case = key == "lck-pair"
    grab = key == "lck-grab"
    linked = child and not fault
    end_ns = 28 if linked else 37
    pending, rows = [], []
    owner = current = None
    beats = reads = errors = q = data = 0

    def emit(kind, text=""):
        rows.append(f"LCK_{kind} ns={ns}" + (" " + text if text else ""))

    def blocked(who):
        return owner not in (None, who) and not (linked and who == "C" and owner == "A")

    def take(who, kind):
        nonlocal owner
        require(owner is None, "Unexpected contention for a second lock")
        emit("WAIT", f"who={who} kind={kind} blocked=0")
        owner = who
        emit("HAVE", f"who={who} own=1")

    def release(who):
        nonlocal owner
        require(owner == who, "Unlock by a different sequence")
        emit("RELEASE", f"who={who}")
        owner = None

    def request(who, op):
        emit("REQ", f"who={who} op={op} own={int(owner==who)} blocked={int(blocked(who))}")
        pending.append((who, op))

    for ns in range(6, end_ns+1):
        if ns == 6:
            emit("BEGIN", f"case={key} fault={int(fault)} q=00")
            if not grab:
                take("A", "lock")
            request("A", "W")
        if pair_case:
            if ns == 8:
                request("B", "W")
            if ns == (17 if fault else 27):
                release("A")
            if ns == 18:
                request("A", "R")
        if child:
            if ns == 17:
                emit("PARENT", f"who=C linked={int(linked)}")
                request("C", "R")
            if ns == 28:
                emit("LIMIT", f"reads={reads}")
                release("A")
        if grab:
            if ns == 11:
                request("B", "W")
            if ns == 12:
                if not fault:
                    take("C", "grab")
                request("C", "R")
            if ns == 27 and not fault:
                release("C")
        if ns % 10 == 0:
            require(current is None, "In-flight access")
            current = next((r for r in pending if not blocked(r[0])), None)
            if current is None:
                emit("IDLE")
            else:
                pending.remove(current)
                who, op = current
                emit("GRANT", f"who={who} op={op}")
        if current and ns % 10 == 5:
            beats += 1
            payload = q if op == "R" else {"A": 0xA5, "B": 0x3C}[who]
            emit("PIN", f"who={who} op={op} data={payload:02x} old={q:02x}")
            if op == "R":
                reads += 1
                data = payload
            else:
                q = payload
            bad = int(op == "R" and (payload != 0xA5 or ns > 25))
        if current and ns % 10 == 6:
            errors += bad
            emit("CHECK", f"q={q:02x} bad={bad}")
        if current and ns % 10 == 7:
            current = None
    require(not pending and owner is None and current is None and errors == int(fault) and reads == 1,
            "Inconsistent exercise plan")
    rows.append(f"RESULT beats={beats} reads={reads} data={data:02x} errors={errors} end_ns={end_ns}")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-lock-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"lck-pair": 1, "lck-child": 2, "lck-grab": 0}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot lck_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {lck_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test lock_test...", "\nLCK_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(162) @ {end_ns*1000}: uvm_test_top [LOCK_CHECK] read contract failed for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:LCK_.*|RESULT .*)$", log, re.M)
    require(events == traces and "\n".join(traces[:-1]) + "\n" in log,
            f"{label}: timing, ownership, scheduling or readback mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("LOCK_CHECK")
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
