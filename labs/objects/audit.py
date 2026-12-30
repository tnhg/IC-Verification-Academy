"""Offline evidence checks for the UVM object snapshot experiment."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
ID = "object-snapshot"
SIM = ("xsim", "sim", "-sv_seed", "1", "-runall")
CMDS = (("xvlog", "-sv", "-L", "uvm", "exercise.sv"),
        ("xelab", "-timescale", "1ns/1ps", "-mt", "4", "-L", "uvm", "experiment", "-s", "sim"),
        SIM, (*SIM, "-testplusarg", "FAULT"))


def require(ok, why):
    if not ok:
        raise ValueError(why)


def expected(fault):
    # raw always observes the latest write. Only a private child preserves 0x11.
    saved = "22" if fault else "11"
    return [
        "COPY src=monitor dst=archive tag=1 addr=10 data=11 equal=1",
        "WRITE ns=0 tag=1 addr=10 data=11",
        f"CREATE factory=replacement clone=frame name=monitor same_outer=0 same_child={int(fault)}",
        f"EDIT ns=1 archived={saved} current=22 equal={int(fault)} differences={int(not fault)}",
        "WRITE ns=1 tag=2 addr=20 data=22",
        f"HISTORY raw_same=1 raw=22/22 clone_same=0 snapshots={saved}/22",
        "POLICY limit=1 equal=0 differences=2",
        "RECHECK equal=1 differences=0",
        f"RESULT archived={saved} first={saved} second=22 end_ns=2",
    ]


def load_cases():
    cases = json.loads((ROOT/"cases.json").read_text(encoding="utf-8"))
    require(len(cases) == 1, "Unexpected case count")
    case = cases[0]
    require(case["id"] == ID and case["lesson"] == "uvm-object-copy", "Unexpected exercise or lesson")
    require(case["file"] == f"src/{ID}.sv" and case["log"] == f"logs/{ID}.log" and
            case["faultLog"] == f"logs/{ID}-fault.log", "Unexpected paths")
    require(case["result"] == expected(False)[-1] and case["answer"] == 2 and
            len(set(case["options"])) == len(case["options"]) == 3, "Inconsistent prediction")
    require(all(case[k].strip() for k in ("title", "question", "why")), "Empty teaching text")
    return cases


def header(case, source, fault):
    mode = "NEGATIVE_CONTROL" if fault else "NORMAL"
    return f"CASE {ID} {mode}\nSHA256 {hashlib.sha256(source).hexdigest()} {case['file']}\n"


def check(case, log, fault):
    label = f"{ID} {'fault' if fault else 'normal'}"
    require(log.startswith(header(case, (ROOT/case["file"]).read_bytes(), fault)), f"{label}: stale source")
    commands = [CMDS[0], CMDS[1], CMDS[2 + int(fault)]]
    require(re.findall(r"^\$ (.*)$", log, re.M) == [" ".join(c) for c in commands],
            f"{label}: wrong simulator command")
    launches = re.findall(r"^# xsim .*?$", log, re.M)
    require(len(launches) == 1 and ("-testplusarg FAULT" in launches[0]) == fault and "-sv_seed 1" in launches[0],
            f"{label}: runtime mode or seed")
    require(not re.search(r"^(?:ERROR|FATAL|CRITICAL WARNING):", log, re.M | re.I) and "WATCHDOG" not in log,
            f"{label}: tool error")
    for warning in re.findall(r"^WARNING:.*$", log, re.M):
        require("[XSIM 43-4468]" in warning and "xlnx_uvm_package.sv" in warning and "RANDC variable" in warning,
                f"{label}: unreviewed {warning}")
    markers = ["Built simulation snapshot sim", "$ xsim ", "****** xsim v", "\nUVM-1.2\n",
               "Running test snapshot_test...", "\nRESULT ", "[TEST_DONE] 'run'",
               "--- UVM Report Summary ---", "$finish called at time : 2 ns"]
    positions = [log.find(s) for s in markers]
    require(all(log.count(s) == 1 for s in markers) and positions == sorted(positions),
            f"{label}: incomplete or duplicated XSim/UVM run")
    rows = re.findall(r"^(?:COPY|WRITE|CREATE|EDIT|HISTORY|POLICY|RECHECK|RESULT) .*$", log, re.M)
    require(rows == expected(fault), f"{label}: wrong observations {rows!r}")

    # The two-field mismatch emits a single detail followed by a separate summary.
    messages = re.findall(r"^UVM_INFO .*?@ (\d+): reporter \[MISCMP\] (.+)$", log, re.M)
    wanted = [] if fault else [
        ("1000", r"Miscompare for archive\.data: lhs = 'h11 : rhs = 'h22"),
        ("1000", r"1 Miscompare\(s\) for object monitor@\d+ vs\. archive@\d+")]
    wanted.extend([("2000", r"Miscompare for monitor\.addr: lhs = 'h20 : rhs = 'h10"),
                   ("2000", r"2 Miscompare\(s\) \(1 shown\) for object wrong@\d+ vs\. monitor@\d+")])
    require(len(messages) == len(wanted) and
            all(t == want and re.fullmatch(pat, msg) for (t, msg), (want, pat) in zip(messages, wanted)),
            f"{label}: unexpected mismatch details {messages!r}")
    require(re.findall(r"^\[MISCMP\] +(\d+)$", log, re.M) == [str(len(wanted))], f"{label}: MISCMP count")
    for severity in ("WARNING", "ERROR", "FATAL"):
        count = int(fault and severity == "ERROR")
        totals = re.findall(rf"^UVM_{severity} *: *(\d+) *$", log, re.M)
        lines = re.findall(rf"^UVM_{severity} (?! *:).*$", log, re.M)
        require(totals == [str(count)] and len(lines) == count, f"{label}: wrong UVM_{severity}")
        if count:
            require(lines[0].endswith("@ 2000: uvm_test_top [SNAPSHOT] a later edit changed the first snapshot"),
                    f"{label}: wrong negative control")
            require(log.index("\nRESULT ") < log.index(lines[0]) < log.index("[TEST_DONE] 'run'"),
                    f"{label}: failure outside expected interval")
    require(re.findall(r"^\[SNAPSHOT\] +(\d+)$", log, re.M) == (["1"] if fault else []),
            f"{label}: SNAPSHOT count")


def audit(case):
    for fault, key in ((False, "log"), (True, "faultLog")):
        log = (ROOT / case[key]).read_text(encoding="utf-8")
        check(case, log, fault)


def summary(case):
    return f"PASS {ID} {case['result']} negative_control=detected"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?", default="all", choices=["all", ID])
    parser.parse_args()
    case, = load_cases()
    audit(case)
    print(summary(case))
