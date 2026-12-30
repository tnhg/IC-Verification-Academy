"""Check both PWM archives offline. No simulator or network is needed."""
from datetime import datetime
import json

from run import (ROOT, SOURCE, sha, sources, rtl_bytes, commands, verify_output,
                 ORIGINAL, DELAYED, PASS, DETECTED)


def require(condition, context):
    if not condition:
        raise ValueError(context)


def verify_transcript(text, fault):
    rows = iter(text.splitlines())

    def expect(line):
        actual = next(rows, None)
        require(actual == line, f"Expected {line!r}, got {actual!r}")

    expect(SOURCE["repo"] + " @ " + SOURCE["commit"])
    require(datetime.fromisoformat(next(rows)).tzinfo is not None, "Missing time zone")
    expect("Icarus Verilog version 11.0 (stable) ()")
    expect("LIBRARY labs/bonus/.runtime (-B and -M)")
    expect("RTL " + (DELAYED if fault else ORIGINAL))
    expect(f"SHA256 {sha(rtl_bytes(fault))} rtl/pwm.sv")
    expect("SHA256 " + sha((ROOT / "pulse_check.sv").read_bytes()) + " pulse_check.sv")
    for case, cmd in commands(fault):
        expect("$ " + " ".join(cmd))
        output = []
        for line in rows:
            if line.startswith("EXIT "):
                require(line == ("EXIT 1" if case == "delayed" else "EXIT 0"), line)
                break
            output.append(line)
        else:
            raise ValueError("Missing exit status")
        if case:
            verify_output(case, output)
        else:
            require(not output, "Unexpected compiler diagnostic")
    expect(DETECTED if fault else PASS)
    require(next(rows, None) is None, "Unexpected data after verdict")


def verify_archives():
    expected = {"source.json", "run.py", "pulse_check.sv", "logs/pwm.log", "logs/pwm.fault.log"}
    evidence = json.loads((ROOT / "evidence.json").read_text(encoding="utf-8"))
    require(set(evidence) == expected, "Evidence list changed")
    for path, digest in evidence.items():
        require(sha((ROOT / path).read_bytes()) == digest, f"Changed evidence: {path}")
    require(len(dict(sources())) == 7, "Incomplete source snapshot")
    require(SOURCE["commit"] == "e10085df7149e3ac4cc342e7f480bc15eadd289c", "Commit changed")
    for fault, name in [(False, "pwm.log"), (True, "pwm.fault.log")]:
        verify_transcript((ROOT / "logs" / name).read_text(encoding="utf-8"), fault)


def audit():
    verify_archives()
    row, = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    expected = dict(id="pwm", repo=SOURCE["repo"], commit=SOURCE["commit"], passed=11,
                    license="MIT", log="logs/pwm.log", command="python labs/basics/run.py pwm")
    for key, value in expected.items():
        require(row[key] == value, "Index mismatch: " + key)
    for item in row["files"]:
        path = (ROOT / item["path"]).resolve()
        require(ROOT in path.parents and path.is_file(), item["path"])
    print("OK PWM: 7 pinned source files, 8 upstream + 3 independent checks, delayed pulse detected")


if __name__ == "__main__":
    audit()
