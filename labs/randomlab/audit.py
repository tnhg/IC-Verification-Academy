"""Check each step in the UVM stimulus path without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("rnd-guard", "rnd-macro", "rnd-hook")
TARGET = dict(zip(IDS, ("34", "3c", "52")))
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "rnd_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "rnd_lab", "-R", "-f", "test.args", "-sv_seed", "1")
RNDFLD = "UVM_WARNING rnd-macro.sv(7) @ 1000: uvm_test_top.sqr@@bytes [RNDFLD] Randomization failed in uvm_do_with action"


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


def expected(key, fault, residue):
    """The failure byte is a diagnostic observation, never a solver contract."""
    target = TARGET[key]
    macro = key == "rnd-macro"
    early = key == "rnd-guard"
    wants = [target, "f2"] if early else ["f2" if macro and fault else target]
    rows = [f"RND_BEGIN ns=0 case={key} fault={int(fault)} target={target}"]
    sent = []
    invalid = 0
    for i, want in enumerate(wants):
        now = 1 + 10 * i
        ok = 0x20 <= int(want, 16) <= 0x7e
        mode = "macro" if macro else "manual"
        rows.append(f"RND_TRY ns={now} mode={mode} want={want}")
        grant = f"RND_GRANT ns={now} item=1"
        if not early:
            rows.append(grant)
        old = sent[-1] if i else "0d"
        rows.append(f"RND_PRE ns={now} data={old} ready=0")
        solved = want if ok else residue
        if ok:
            rows.append(f"RND_POST ns={now} data={solved} ready=1")
        else:
            where = 7 if macro else 16
            rows.append(f"WARNING: File: {key}.sv Line: {where} : randomize failed to meet constraint.")
            if macro:
                rows.append(RNDFLD)
        if not macro:
            rows.append(f"RND_RETURN ns={now} ok={int(ok)} data={solved}")
        if early and not ok and not fault:
            rows.append(f"RND_BLOCK ns={now} reason=no_solution")
            break
        if early:
            rows.append(grant)
        outgoing = "53" if key == "rnd-hook" and fault else solved
        sent.append(outgoing)
        invalid += int(not ok)
        rows.extend([f"RND_MID ns={now} before={solved} after={outgoing}",
                     f"RND_DRIVE ns={now} data={outgoing} ready={int(ok)} n={len(sent)}",
                     f"RND_PIN ns={now+4} data={outgoing} n={len(sent)}",
                     f"RND_DONE ns={now+9}"])
    rows.append(f"RESULT taken={len(sent)} invalid={invalid} hits={len(sent)} "
                f"last={sent[-1]} end_ns={len(sent)*10+6}")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-" + key, f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] in range(3), f"{key}: quiz")
        require(case["result"] == expected(key, False, "00")[-1], f"{key}: wrong nominal result")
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
    # A solve failure can produce a different residue on a different tool/build.
    # Capture it once, then require the exact same byte along the remaining path.
    residue = "00"
    if key == "rnd-guard" or (key == "rnd-macro" and fault):
        first = r"RND_RETURN ns=11 ok=0 data=" if key == "rnd-guard" else r"RND_MID ns=1 before="
        m = re.search("^" + first + r"([a-f0-9]{2})\b", log, re.M)
        require(m, f"{label}: missing first observation after failed solve")
        residue = m[1]
    traces = expected(key, fault, residue)
    solver = [s for s in traces if s.startswith("WARNING:")]
    warnings = re.findall(r"^WARNING:.*$", log, re.M)
    require(len(warnings) == 1 + len(solver) and warnings[1:] == solver and
            "[XSIM 43-4468]" in warnings[0] and "xlnx_uvm_package.sv" in warnings[0] and
            "RANDC variable" in warnings[0], f"{label}: simulator diagnostics")
    end_ns = 26 if key == "rnd-guard" and fault else 16
    args = plusargs(key, fault)
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot rnd_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {rnd_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test random_test...", "\nRND_BEGIN ", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(148) @ {end_ns*1000}: uvm_test_top [RND_CHECK] expected one solved transfer of {TARGET[key]}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [TEST_DONE]", f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:RND_.*|RESULT .*|WARNING: File: .*|UVM_WARNING (?! *:).*)$", log, re.M)
    require(events == traces, f"{label}: wrong event sequence, payload or time")
    warning = key == "rnd-macro" and fault
    counts = [("INFO", "4"), ("WARNING", str(int(warning))), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("RND_CHECK")
    if warning:
        ids.add("RNDFLD")
    require(sorted(re.findall(r"^\[([^]]+)\]\s+(\d+)$", log, re.M)) == sorted((x, "1") for x in ids),
            f"{label}: report ID counts")
    actual = re.findall(r"^UVM_(?:ERROR|FATAL) (?! *:).*$", log, re.M)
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
