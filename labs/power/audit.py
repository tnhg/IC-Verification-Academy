"""Audit the frozen source, synthesis, Icarus probes and real SVA samples offline."""
from datetime import datetime, timedelta
from hashlib import sha256
import json

from checks import (ROOT, META, IV, VVP, YOSYS, VERILATOR, UPSTREAM, PROBES, BUILD, SVA, PLAY,
                    MUTATION, SUMMARY, DETECTED, require, sources, clean, check_synth, check_matrix, check_trace)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def validate(text, fault=False, matrix=None):
    header, stamp, body = text.split("\n", 2)
    require(header == f"{META['repo']} @ {META['commit']}", "Wrong source")
    require(datetime.fromisoformat(stamp).utcoffset() == timedelta(0), "Non-UTC timestamp")

    def consume(fragment):
        nonlocal body
        require(body.startswith(fragment), "Missing evidence: " + fragment.lstrip().splitlines()[0][:70])
        body = body[len(fragment):]

    def result(command, output=""):
        consume(f"\n$ {command}\n{output}EXIT 0\n")

    def tools(path, count):
        packages = json.loads((ROOT.parent / path / "packages.json").read_text(encoding="utf-8"))
        require(len(packages) == count, "Wrong package count")
        for name, spec in packages.items():
            consume(f"DEB {name} {spec['sha256']}\n")

    if fault:
        consume(MUTATION + "\n")
    else:
        consume(IV + "\n" + VVP + "\n")
        tools("apbtimer", 8)
        result("yosys -V", YOSYS + "\n")
        result("make test", UPSTREAM)
        consume("\n$ make synth\n")
        report, body = body.split("EXIT 0\n", 1)
        consume(check_synth(report) + "\n")
        for name, expected in PROBES.items():
            result(BUILD.format(name))
            result(f"vvp -N {name}.vvp", expected)
        data = (ROOT / "logs/transitions.txt").read_bytes() if matrix is None else matrix
        consume(check_matrix(data) + "\n")
    tools("nmea", 6)
    result("verilator --version", VERILATOR + "\n")
    result("g++ -dumpfullversion", "10.5.0\n")
    consume("\n$ " + SVA + "\n")
    build, body = body.split("EXIT 0\n", 1)
    clean(build)
    require("Vtimeline" in build and "g++" in build and "-std=c++20" in build
            and "\n$ " not in build and "\nEXIT " not in build, "Unexpected Verilator build")
    consume("\n$ " + PLAY + "\n")
    tail = f"EXIT {-6 if fault else 0}\n{DETECTED if fault else SUMMARY}\n"
    require(body.endswith(tail), "Wrong exit or verdict")
    check_trace(body[:-len(tail)], fault)


def audit():
    tree = dict(sources())
    require(b"MIT License" in tree["LICENSE"] and b"Copyright (c) 2026 Sundaram S S" in tree["LICENSE"],
            "License mismatch")
    require(b"make test" in tree[".github/workflows/rtl.yml"] and
            b"make synth" in tree[".github/workflows/rtl.yml"], "Missing CI")
    entry, = json.loads(read("index.json"))
    require(all(entry[k] == META[k] for k in ("repo", "commit", "license")), "Attribution")
    require(entry["id"] == "power" and entry["passed"] == 5
            and entry["command"] == "python labs/power/run.py power" and entry["log"] == "logs/power.log",
            "Project fields")
    require(all((ROOT / f["path"]).is_file() for f in entry["files"]) and
            any(f["path"] == "logs/power.fault.log" for f in entry["files"]), "Missing lesson source")
    evidence = json.loads(read("evidence.json"))
    require(set(evidence) == {"source.json", "run.py", "checks.py", "deadline.sv", "interlock.sv",
                              "matrix.sv", "timeline.sv", "logs/power.log", "logs/power.fault.log",
                              "logs/transitions.txt"}, "Bad inventory")
    for rel, digest in evidence.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Changed evidence: " + rel)
    validate(read("logs/power.log"))
    validate(read("logs/power.fault.log"), fault=True)
    print("OK power | 11 upstream files | 651 cells | 81 deadlines | 1280 transitions | 6 assertions")


if __name__ == "__main__":
    audit()
