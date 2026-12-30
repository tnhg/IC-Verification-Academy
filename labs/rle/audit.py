"""Offline integrity and semantic checks. No external executable or cached .deb is needed."""
from datetime import datetime, timedelta
from hashlib import sha256
import json

from cases import Case, require
from checks import (ROOT, META, IV, VVP, YOSYS, UPSTREAM, RESET, REPLAY, BUILD, PLAY, MUTATION,
                    SUMMARY, DETECTED, sources, check_synth, check_trace)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def validate(text, fault=False, outputs=None):
    # Parse exactly one ordered transcript. Extra or skipped commands cannot hide in the log.
    header, stamp, body = text.split("\n", 2)
    require(header == f"{META['repo']} @ {META['commit']}", "Wrong source")
    require(datetime.fromisoformat(stamp).utcoffset() == timedelta(0), "Non-UTC timestamp")

    def consume(fragment):
        nonlocal body
        require(body.startswith(fragment), "Missing or changed evidence: " + fragment.splitlines()[0][:80])
        body = body[len(fragment):]

    def result(command, output=""):
        consume(f"\n$ {command}\n{output}EXIT 0\n")

    if fault:
        consume(MUTATION + "\n")
    consume(IV + "\n" + VVP + "\n")
    if not fault:
        packages = json.loads((ROOT.parent / "apbtimer/packages.json").read_text(encoding="utf-8"))
        require(len(packages) == 8, "Wrong synthesis bundle")
        for name, spec in packages.items():
            consume(f"DEB {name} {spec['sha256']}\n")
        result("yosys -V", YOSYS + "\n")
        result("make test", UPSTREAM)
        consume("\n$ make synth\n")
        report, body = body.split("EXIT 0\n", 1)
        consume(check_synth(report) + "\n")
        result(BUILD.format("reset_probe"))
        result("vvp -N reset_probe.vvp", RESET)
        result(BUILD.format("replay"))
        for name, expected in REPLAY.items():
            trial = Case(name)
            consume(trial.stamp + "\n")
            result(trial.command, expected)
            data = (ROOT / "logs" / (name + ".runs")).read_bytes() if outputs is None else outputs[name]
            consume(trial.check(data) + "\n")
    result(BUILD.format("timeline"))
    consume("\n$ " + PLAY + "\n")
    tail = f"EXIT {int(fault)}\n{DETECTED if fault else SUMMARY}\n"
    require(body.endswith(tail), "Wrong exit or verdict")
    check_trace(body[:-len(tail)], fault)


def audit():
    tree = dict(sources())
    require(b"MIT License" in tree["LICENSE"] and b"Copyright (c) 2026 Sundaram S S" in tree["LICENSE"],
            "License mismatch")
    require(b"make test" in tree[".github/workflows/rtl.yml"] and
            b"make synth" in tree[".github/workflows/rtl.yml"], "Missing CI")
    entry, = json.loads(read("index.json"))
    require(all(entry[k] == META[k] for k in ("repo", "commit", "license")), "Wrong attribution")
    require(entry["id"] == "rle" and entry["passed"] == 5
            and entry["command"] == "python labs/rle/run.py rle" and entry["log"] == "logs/rle.log",
            "Unexpected project fields")
    require(all((ROOT / f["path"]).is_file() for f in entry["files"]) and
            any(f["path"] == "logs/rle.fault.log" for f in entry["files"]), "Missing lesson source")
    evidence = json.loads(read("evidence.json"))
    require(set(evidence) == {"source.json", "run.py", "cases.py", "checks.py", "reset_probe.sv",
                              "replay.sv", "timeline.sv", "logs/rle.log", "logs/rle.fault.log",
                              "logs/limits.runs", "logs/mixed.runs"}, "Bad inventory")
    for rel, digest in evidence.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Changed evidence: " + rel)
    validate(read("logs/rle.log"))
    validate(read("logs/rle.fault.log"), fault=True)
    print("OK rle | 11 upstream files | 398 cells | 4 probes | 1401 frames decoded | early tail detected")


if __name__ == "__main__":
    audit()
