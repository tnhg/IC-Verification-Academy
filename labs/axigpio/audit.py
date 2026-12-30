"""Offline audit of the original repository, normal run, negative run and optional build."""
from hashlib import sha256
import json
import re

from extras import PACKAGES
from run import (DETECTED, FULL, MARKERS, META, NEW, OLD, ROOT, RTL, SUMMARY,
                 check_collision, check_upstream, no_diagnostics, require, sources)


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def status(text, name, expected):
    require(text.startswith(f"{META['repo']} @ {META['commit']}\n"), "Wrong source " + name)
    require(text.count("Icarus Verilog version 12.0 (stable)") == 1 and
            text.count("Icarus Verilog runtime version 12.0 (stable)") == 1,
            "Wrong simulation software " + name)
    require(text.rstrip().endswith(expected), "Wrong verdict " + name)
    no_diagnostics(text.replace(expected, ""))


def audit():
    files = dict(sources())
    expected = {".gitignore", "LICENSE", "Makefile", "README.md", *RTL,
                "tb/axi4l_protocol_checker.sv", "tb/tb_axi4l_gpio_timer.sv"}
    require(set(files) == expected and b"Copyright (c) 2026 Nexatiron" in files["LICENSE"],
            "Missing upstream source or copyright notice")
    record, = json.loads(read("index.json"))
    for key in ("repo", "commit", "license"):
        require(record[key] == META[key], "Mismatched " + key)
    require(record["id"] == "axigpio" and record["passed"] == 12 and
            record["log"] == "logs/axigpio.log" and
            record["command"] == "python labs/axigpio/run.py axigpio", "Bad entry")
    for item in record["files"]:
        require((ROOT / item["path"]).is_file(), "Missing lesson file " + item["path"])
    log_files = [f"logs/axigpio{suffix}.log" for suffix in ("", ".fault", ".all")]
    manifest = json.loads(read("evidence.json"))
    require(set(manifest) == {"source.json", "run.py", "extras.py", "probes.sv", *log_files},
            "Bad evidence inventory")
    for rel, digest in manifest.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Evidence changed: " + rel)

    normal, negative, extra = map(read, log_files)
    status(normal, "normal", SUMMARY)
    status(negative, "fault", DETECTED)
    status(extra, "extra", FULL)
    require("Scratch only:" not in normal + extra and
            negative.count(f"Scratch only: rtl/timer_core.v {OLD} => {NEW}") == 1,
            "Wrong source mutation")
    for text, bad in ((normal, False), (negative, True)):
        require(text.count("$ make sim\n") == 1, "Missing original Makefile invocation")
        upstream, probes = text.split("$ iverilog -g2012 -Wall -s probes")
        check_upstream(upstream, bad)
        check_collision(probes.replace(SUMMARY, ""), bad)
        require(re.findall(r"(?m)^EXIT (\d+)$", text) ==
                (["2", "0", "1"] if bad else ["0"] * 5), "Wrong exit sequence")
    for name, marker in MARKERS.items():
        require(normal.count("$ vvp -N probes.vvp +" + name) == 1 and
                normal.count(marker) == 1, "Missing positive result " + name)
    require(re.findall(r"(?m)^LANES order=(\d) masks=16 out=12345678$", normal) == list("012"),
            "Incomplete WSTRB sweep")
    require("FATAL:" not in normal and negative.count("FATAL:") == 2,
            "Unexpected fatal diagnostic")
    checks, wave = extra.split("$ make wave\n")
    check_upstream(checks)
    check_upstream(wave.split("$ make clean\n")[0])
    require(re.findall(r"(?m)^EXIT (\d+)$", extra) == ["0"] * 3, "Bad optional return code")
    for name, (_, digest, _) in PACKAGES.items():
        require(extra.count(f"VERIFIED {name} sha256={digest}") == 1, "Bad package " + name)
    require("$ make all\n" in checks and checks.count("Verilator 5.054") == 3 and
            "-GADDR_WIDTH=12 -GGPIO_WIDTH=32" in checks and "-GADDR_WIDTH=8  -GGPIO_WIDTH=8" in checks,
            "Incomplete parameter checks")
    require("Yosys 0.9" in checks and "check -assert" in checks and
            "found and reported 0 problems." in checks, "Incomplete Yosys report")
    require(re.search(r"VCD bytes=[1-9]\d{5,} end_ps=23865000", wave) and
            "$ make clean\n" in wave, "Waveform missing or truncated")
    print("OK axigpio: 9 original files, 9 upstream scenarios, 856 checks, 3 probes, "
          "W1C fault caught twice, upstream lint + synth + wave + clean")


if __name__ == "__main__":
    audit()
