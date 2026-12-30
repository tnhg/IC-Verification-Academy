"""Validate the normal and fault XSim transcripts for each UVM reset exercise."""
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
LESSONS = {"reset-kinds": "uvm-ral-reset", "reset-fields": "uvm-ral-reset",
           "reset-check": "uvm-ral-mirror"}
ERROR = {
    "reset-kinds": r"\[RESET_KIND\] SOFT reset did not restore 34",
    "reset-fields": r"\[RESET_FIELD\] the upper field should preserve desired b and mirror a",
    "reset-check": (r'\[RegModel\] Register "model.ctrl" value read from DUT \(0x0*3d\) '
                    r'does not match mirrored value \(0x0*3c\)'),
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def expected(name, fault):
    """Predict both model and signal observations without reading the SV output."""
    if name == "reset-kinds":
        desired, mirrored = (0xab, 0x9a) if fault else (0x34, 0x34)
        return [f"HARD value=12 has_soft={int(not fault)}",
                f"BEFORE desired=ab mirrored=9a soft_get_reset={desired:x}",
                f"RESULT hard=12 before=ab/9a soft={desired:x}/{mirrored:x}"]
    if name == "reset-fields":
        hi_desired = 7 if fault else 0xb
        hi_mirror = 7 if fault else 0xa
        desired = (hi_desired << 4) | 3
        mirrored = (hi_mirror << 4) | 3
        return ["BEFORE desired=b6 mirrored=a5", f"HAS register=1 hi={int(fault)} lo=1",
                f"RESULT desired={desired:x} mirrored={mirrored:x} hi_get_reset={hi_desired:x} "
                f"needs_update={int(desired != mirrored)}"]
    q = 0x3c ^ int(fault)
    return ["WRITTEN mirror=a5 q=a5", "MODEL_ONLY mirror=3c q=a5",
            f"PIN_RESET expected=3c q={q:x}", f"BACKDOOR reads=1 q={q:x}",
            f"RESULT model_only=3c/a5 after_pin={q:x} status=UVM_IS_OK final_mirror={q:x}"]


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
    evidence = re.findall(r"^(?:HARD|BEFORE|HAS|WRITTEN|MODEL_ONLY|PIN_RESET|BACKDOOR|RESULT) .*$",
                          log, re.M)
    require(evidence == expected(name, fault), f"{label}: wrong observations {evidence!r}")
    for severity in ("WARNING", "ERROR", "FATAL"):
        count = int(fault and severity == "ERROR")
        totals = re.findall(rf"^UVM_{severity} *: *(\d+) *$", log, re.M)
        lines = re.findall(rf"^UVM_{severity} (?! *:).*$", log, re.M)
        require(totals == [str(count)] and len(lines) == count, f"{label}: wrong UVM_{severity}")
        if count:
            require(re.search(ERROR[name] + r"\s*$", lines[0]), f"{label}: wrong control failure")
            if name == "reset-check":
                require(log.index("\nBACKDOOR ") < log.index(lines[0]) < log.index("\nRESULT "),
                        f"{label}: comparison did not follow the backdoor read")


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
