"""Independently replay each event and check archived XSim evidence, without Vivado."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scoreboard.sv"
COMMANDS = (
    ("xvlog", "-sv", "scoreboard.sv"),
    ("xelab", "-timescale", "1ns/1ps", "-mt", "off", "reorder_demo", "-s", "sim"),
    ("xsim", "sim", "-sv_seed", "1", "-runall"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_cases(path=ROOT / "cases.json"):
    cases = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(cases, list) and cases, "Missing cases")
    seen = set()
    for case in cases:
        name = case["id"]
        require(re.fullmatch(r"[a-z]+(?:-[a-z]+)*", name)
                and name not in seen and name != "all", f"Invalid or duplicate id {name}")
        seen.add(name)
        require(case["log"] == f"labs/reorder/logs/{name}.log"
                and case["source"] == "labs/reorder/scoreboard.sv", f"{name}: wrong path")
        for field in ("title", "summary", "explanation", "tip"):
            require(isinstance(case[field], str) and case[field].strip(), f"{name}: {field}")
        require(isinstance(case["events"], list) and case["events"], f"{name}: empty trace")
        for event in case["events"]:
            require(isinstance(event, list) and len(event) == 3, f"{name}: invalid event")
            op, key, value = event
            require(op in ("req", "rsp") and type(key) is int and 0 <= key < 4
                    and type(value) is int and 0 <= value < 256, f"{name}: invalid {event}")
        for field in ("expected", "fifoExpected"):
            require(type(case[field]) is int and 0 <= case[field] <= len(case["events"]) + 1,
                    f"{name}: invalid {field}")
        replay(case)
    return cases


def stimulus(case):
    return "".join(f"observe({op.upper()}, {key}, {data});\n"
                   for op, key, data in case["events"]).encode("ascii")


def header(case, source, events):
    return (f"CASE {case['id']}\nSHA256 {sha256(source).hexdigest()} scoreboard.sv\n"
            f"SHA256 {sha256(events).hexdigest()} events.svh\n")


def replay(case):
    """Use a flat issue list and linear search, independent of the SV array of queues."""
    pending = {"BYID": [], "FIFO": []}
    first = {"BYID": 0, "FIFO": 0}
    trace = []
    for step, (op, key, data) in enumerate(case["events"], 1):
        trace.append(f"EVENT {step} {op} id={key} data={data}")
        for mode, entries in pending.items():
            if op == "req":
                entries.append((key, data))
                action = "PUSH"
            else:
                index = next((i for i, (k, _) in enumerate(entries)
                              if mode == "FIFO" or k == key), None)
                if index is None:
                    action = "UNEXPECTED"
                else:
                    exp_id, exp_data = entries.pop(index)
                    if exp_id != key:
                        action = f"WRONG_ID expected={exp_id}"
                    elif exp_data != data:
                        action = f"BAD_DATA expected={exp_data}"
                    else:
                        action = "MATCH"
                if action != "MATCH" and first[mode] == 0:
                    first[mode] = step
            trace.append(f"{mode} {step} {action}")
    end = len(case["events"]) + 1
    for mode, entries in pending.items():
        if entries and first[mode] == 0:
            first[mode] = end
    trace.append(f"DRAIN {end} by_id_pending={len(pending['BYID'])} fifo_pending={len(pending['FIFO'])}")
    trace.append(f"RESULT by_id_first={first['BYID']} fifo_first={first['FIFO']}")
    require((first["BYID"], first["FIFO"]) == (case["expected"], case["fifoExpected"]),
            f"{case['id']}: JSON does not agree with Python replay: {first}")
    return trace


def check(case, log):
    name = case["id"]
    require(log.startswith(header(case, SOURCE.read_bytes(), stimulus(case))),
            f"{name}: wrong source, input events, or case")
    require(re.findall(r"^\$ (.*)$", log, re.M) == [" ".join(c) for c in COMMANDS],
            f"{name}: missing or unexpected commands")
    require(not re.search(r"^\s*(?:(?:CRITICAL )?WARNING|ERROR|FATAL):", log, re.I | re.M),
            f"{name}: simulator warning or error")
    require("Built simulation snapshot sim" in log and re.search(r"^\*+ xsim v\d", log, re.M),
            f"{name}: missing elaboration or simulator banner")
    expected = replay(case)
    actual = re.findall(r"^(?:EVENT|BYID|FIFO|DRAIN|RESULT)\b.*$", log, re.M)
    require(len(expected) == len(actual), f"{name}: extra or missing evidence")
    for wanted, got in zip(expected, actual):
        require(wanted == got, f"{name}: expected {wanted!r}, observed {got!r}")
    require(log.count("$finish called at time") == 1
            and log.index("$ xsim ") < log.index("\nEVENT ") < log.index("\nRESULT ")
            < log.index("$finish called at time"), f"{name}: missing clean simulation end")


def audit(case):
    check(case, (ROOT / "logs" / f"{case['id']}.log").read_text(encoding="utf-8"))


def summary(case):
    return (f"PASS {case['id']} by_id_first={case['expected']} "
            f"fifo_first={case['fifoExpected']} events={len(case['events'])}")


def main():
    cases = load_cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?", default="all", choices=["all", *[c["id"] for c in cases]])
    args = parser.parse_args()
    for case in cases:
        if args.id in ("all", case["id"]):
            audit(case)
            print(summary(case), flush=True)


if __name__ == "__main__":
    main()
