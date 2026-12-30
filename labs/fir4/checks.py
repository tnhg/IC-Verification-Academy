"""Check evidence by replaying the oracle. A simulator error is never a pass."""
import json
import re
from datetime import datetime
from setup_tools import IV, VVP, ORIGIN, MUTANT, MUT_SHA, RTL, VENDOR, digest, check
from run import SHORT, FULL, COMPILE
from oracle import plan, DEMO
import mapping


def payload(text):
    lines = text.splitlines()
    check(lines[:4] == [ORIGIN, IV, VVP, "Python 3.11.13"], "origin or tool version")
    check(lines[4].startswith("UTC ") and datetime.fromisoformat(lines[4][4:]).utcoffset().total_seconds() == 0, "UTC")
    return "\n".join(lines[5:]) + "\n"


def validate(text, fault=False):
    body = payload(text)
    m = plan(fault)
    n = len(m.lines)
    debug = m.trace + [m.summary()]
    if fault:
        check(m.diff == [7,8,9] and n == 15, "mutant mismatch window")
        expected = ["MUTANT " + " ".join((MUTANT, RTL, MUT_SHA))]
        end = ["FATAL: probe.sv:54: Unexpected payload first=7 mismatches=3",
               "       Time: 156000  Scope: probe", "EXIT 1"]
    else:
        check(n == 47719 and m.pushed == 19067 and m.popped == 15247 and m.flushed == 3820, "probe reach")
        prefix, sep, probe = body.partition("INPUT ")
        # Entire deterministic transcript, including all three accepted time-unit warnings.
        check(digest(prefix.encode()) == "0688744cd3e17fa525bb99be7c70253e61e57e5e7318ed51b9e3b19eb38b31f9",
              "native commands, diagnostics, counts or exit status")
        check(re.findall(r"^\$ (.+)$", prefix, re.M) == SHORT, "native command list")
        body = sep + probe
        expected = []
        end = ["probe.sv:55: $finish called at 477196000 (1ps)", "EXIT 0"]
    expected += [f"INPUT {n} " + digest("".join(m.lines).encode()), "$ " + COMPILE,
                 "EXIT 0", f"$ vvp probe.vvp +rows={n} +show={len(DEMO)}"]
    check(body.splitlines() == expected + debug + end, "cycle trace, fault signature or completion")
    if fault:
        return "DETECTED fir4 history_while_blocked | first_history=3 first_bad_valid=7 first_bad_pop=8 bad_cycles=3 bad_transfers=2"
    return "PASS fir4 | upstream=3 (376 cycles, 5 impulse samples, 1536 pipeline samples) | probe=47719 cycles accepted=19067 retired=15247 flushed=3820"


def validate_csv(text, tail):
    data = (VENDOR / "examples/samples.txt").read_text("utf8")
    values = [int(v) for v in data.splitlines() if v and not v.startswith("#")]
    samples = values + ([0,0,0] if tail else [])
    stem = "tail" if tail else "file-stream"
    expected = [f"CSV {stem}.csv", "index,input_q15,raw,output_q15"]
    for t,x in enumerate(samples):
        acc = sum(samples[t-j]*c for j,c in enumerate([1,3,3,1]) if t>=j)
        expected.append(f"{t},{x},{acc*4096},{acc//8}")
    check("\n".join(expected) + "\n" in text, "CSV " + stem)


def validate_full(text, rom):
    body = payload(text)
    check(re.findall(r"^\$ (.+)$", body, re.M) == FULL[:5] + ["gtkwave build/fir4.vcd"] + FULL[5:], "commands")
    check(re.findall(r"^EXIT (.+)$",body,re.M) == ["0"]*9, "exit status")
    check(not re.search(r"(?im)^\s*(?:fail(?:ed|ure)?\b|error\b|fatal\b|traceback)|^.*\b[1-9]\d* problems\.",body), "unexpected diagnostic")
    diags = [s.lstrip(".") for s in body.splitlines() if re.search(r"(?i)warning:",s)]
    details = json.loads(rom)
    expected = ["warning: Some design elements have no explicit time unit and/or"] * 13
    expected += ["ABC: Warning: The network is combinational (run \"fraig\" or \"fraig_sweep\")."] * 3
    for i in range(4):
        for p,a,b in [("DOADO",64,32),("DOBDO",64,32),("DOPADOP",8,4),("DOPBDOP",8,4)]:
            expected.append(f"Warning: Resizing cell port {details['module']}.rom.0.{i}.{p} from {a} bits to {b} bits.")
    check(sorted(diags) == sorted(expected), "unknown warning or count")
    check(mapping.verify(details) + "\nSNAPSHOT " + digest(rom) + "\n" in body, "ROM verification")
    for tail in (False, True):
        validate_csv(body,tail)
    seeds = re.findall(r"^seed=(\d+) cycles=(\d+) accepted=(\d+) retired=(\d+) (?:reset_)?flushed=(\d+) stalled=(\d+)(?: full_resets=(\d+))?$",body,re.M)
    check(len(seeds) == 13, "seed runs")
    for start,size in [(0,1000381),(8,50042)]:
        batch = seeds[start:start+5]
        check([int(r[0]) for r in batch] == [42,9001,20261214,314159,271828], "seed order")
        check(sum(int(r[1]) for r in batch)==size, "cycle total")
        for row in batch:
            check(int(row[2]) == int(row[3])+int(row[4]) and int(row[5])>0, "lost item")
    check([r[:2] for r in seeds[5:8]] == [('42','200076'),('42','376'),('42','200076')], "test and waves")
    checks = {"SAT proof finished - no model found: SUCCESS!":2, "Induction step proven: SUCCESS!":1,
              "PASS arithmetic: 102401 edge/random cases (Python only)":8,
              "PASS: both RTL implementations match oracle":8, "PASS V3 independent oracle:":5,
              "PASS pipeline round=":6, "PASS stress epoch=":25, "PASS extended BIST trial=":2,
              "PASS BIST trial=":2, "watchdog_detected=1 unknown_word_detected=1 unknown_drain_detected=1":4,
              "PASS board negative control:":2, "PASS board wrapper:":3,
              "PASS board reset synchronizer, mid-test abort, repeated LED status and negative controls":1,
              "PASS stress total=102400 functional_bins=6/6":1, "PASS basys3 wrapper: power-on, re-run, bad vector, watchdog, recovery, empty ROM":1,
              "PASS streaming impulse example: five bit-exact outputs":1, "Ran 8 tests in ":1, "\nOK\n":1,
              '  "direct": 781,':1, '  "shiftadd": 477,':1,
              "WINDOW GTKWave - build/fir4.vcd":1, "GTKWave Analyzer v3.3.103":1, "VCD info: dumpfile build/fir4.vcd opened for output.":2,
              "Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)":11}
    for needle,count in checks.items():
        check(body.count(needle)==count, "missing or repeated " + needle)
    markers = [line for line in body.splitlines() if line.startswith(("PASS", "seed=", "Golden ROM", "4096-word", "VCD ", "Half-power", "f/fs=", "SNAPSHOT"))]
    check(digest("\n".join(markers).encode()) == "57cdd81e17f37362fc1420182fdb75e7201c455ff6db0d6ede5177690b7dc811","regression results or waveform")
    return "PASS fir4 full | V1/V2=1000381 cycles V3=50042 cycle-stress,102400 stress outputs | 6/6 events | math SAT + protocol BMC/induction | 8 file tests | ROM=4096x35 verified"
