"""Check both archived simulation records, all vendor files, and reference consistency offline."""
from datetime import datetime
from hashlib import sha256
import json
import re

from checks import (ROOT, META, SEEDS, CASES, VERSION, DETECTED, SUMMARY, PLAY, BUILD, clean,
                    check_upstream, check_vectors, check_trace, require, sources, upstream)
import vectors


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def review_reference(case, driver):
    """An independent reader of serialized rows checks legal holds, routing and conservation."""
    check_vectors(case, driver)
    old = [None, None]
    waiting = [None, None]
    seen, taken = set(), set()
    resets = 0
    for number, row in enumerate(driver.rows):
        rst, iv, dest, i0, i1, ready, grant, ov, src, o0, o1 = (int(x, 16) for x in row.split())
        offers = [((dest >> s) & 1, value) if (iv >> s) & 1 else None
                  for s, value in enumerate((i0, i1))]
        actual = [((src >> p) & 1, value) if (ov >> p) & 1 else None
                  for p, value in enumerate((o0, o1))]
        require(actual == old, f"Row {number}: queue mismatch")
        require(all(w is None or offers[i] == w for i, w in enumerate(waiting)), "Withdrawn request")
        if rst:
            require(iv == 0 and ready == 0 and grant == 0, "Unexpected reset traffic")
            old = [None, None]
            resets += 1
            continue
        seen.add(tuple(v[0] if v is not None else None for v in actual + offers) + (ready,))
        old = [None if (ready >> p) & 1 else v for p, v in enumerate(actual)]
        waiting = [None, None]
        for s, packet in enumerate(offers):
            accept = bool((grant >> s) & 1)
            require(accept == (packet is not None and old[packet[0]] is None), "Grant or priority error")
            if accept:
                port, word = packet
                require(word not in taken, "Duplicate word")
                taken.add(word)
                old[port] = (s, word)
            else:
                waiting[s] = packet
    require(not any(old + waiting) and len(taken) == driver.accepted, "Undrained driver")
    if case == "matrix":
        require(len(seen) == 324 and resets == 1 and driver.discarded == 0, "Incomplete control matrix")
    else:
        require(resets == 2 and driver.discarded == 2, "Missing reset interruption")


def check_log(text, fault):
    lines = text.splitlines()
    require(lines[0] == f"{META['repo']} @ {META['commit']}", "Wrong source revision")
    require(datetime.fromisoformat(lines[1]).utcoffset().total_seconds() == 0, "Bad UTC stamp")
    packages = json.loads((ROOT.parent / "nmea/packages.json").read_text(encoding="utf-8"))
    require(len(packages) == 6 and [l for l in lines if l.startswith("DEB ")] ==
            [f"DEB {name} {spec['sha256']}" for name, spec in packages.items()], "Tool archive mismatch")
    require(f"$ verilator --version\n{VERSION}\nEXIT 0\n" in text and
            "$ g++ -dumpfullversion\n10.5.0\nEXIT 0\n" in text, "Missing compiler versions")
    commands = ["verilator --version", "g++ -dumpfullversion"]
    prefix, trace_tail = text.split("$ " + PLAY + "\n")
    clean(prefix)
    require("TRACE tick=" not in prefix, "Extra observations")
    if fault:
        require(prefix.count("Scratch only: free_out = (~out_valid) | {2{|out_ready}};") == 1 and
                "PASS " not in prefix, "Wrong injection")
    else:
        require("Scratch only:" not in prefix, "Mutation leaked into normal regression")
        runs = re.findall(r"ENV SIM_SEED=(\w+)\n\n\$ make -C sim run\n(.*?)\nEXIT 0\n", prefix, re.S)
        require(len(runs) == len(SEEDS), "Missing seed")
        for seq, ((env, transcript), case) in enumerate(zip(runs, SEEDS)):
            commands.append("make -C sim run")
            require(env == ("default" if seq == 0 else str(case[0])), "Unexpected seed")
            check_upstream(transcript, case)
        require([l for l in lines if l.startswith("PASS packet_router ")] ==
                [upstream(*case) for case in SEEDS], "Unexpected upstream receipt")
        commands.append(BUILD.format("replay"))
        require(prefix.count("VECTORS case=") == 2 and prefix.count("REPLAY PASS") == 2, "Extra replay")
        for case in CASES:
            driver = getattr(vectors, case)()
            review_reference(case, driver)
            play = f"./obj_dir/Vreplay +CASE={case} +STEPS={len(driver.rows)}"
            commands.append(play)
            receipt = (driver.receipt(case) + "\n\n$ " + play + "\n" + driver.verdict() +
                       "\n- replay.sv:53: Verilog $finish\nEXIT 0\n")
            require(prefix.count(receipt) == 1, "Missing replay evidence: " + case)
    commands.extend([BUILD.format("timeline"), PLAY])
    require([l[2:] for l in lines if l.startswith("$ ")] == commands, "Unexpected command sequence")
    status = "EXIT -6" if fault else "EXIT 0"
    require([l for l in lines if l.startswith("EXIT ")] == ["EXIT 0"] * (len(commands)-1) + [status],
            "Unexpected exit sequence")
    verdict = DETECTED if fault else SUMMARY
    ending = status + "\n" + verdict + "\n"
    require(trace_tail.endswith(ending) and text.count(verdict) == 1, "Missing or repeated verdict")
    check_trace(trace_tail[:-len(ending)], fault)


def audit():
    tree = dict(sources())
    require(b"Apache License" in tree["LICENSE"] and b"Version 2.0" in tree["LICENSE"], "Wrong license")
    entry, = json.loads(read("index.json"))
    require(all(entry[k] == META[k] for k in ("repo", "commit", "license")), "Wrong attribution")
    require(entry["id"] == "router2" and entry["passed"] == len(SEEDS) + len(CASES) + 1
            and entry["command"] == "python labs/router2/run.py router2"
            and entry["log"] == "logs/router2.log", "Wrong project fields")
    require(all((ROOT / f["path"]).is_file() for f in entry["files"]) and
            any(f["path"] == "logs/router2.fault.log" for f in entry["files"]), "Missing study file")
    manifest = json.loads(read("evidence.json"))
    require(set(manifest) == {"source.json", "run.py", "checks.py", "vectors.py", "replay.sv",
                              "timeline.sv", "logs/router2.log", "logs/router2.fault.log"}, "Bad evidence list")
    for rel, digest in manifest.items():
        require(sha256((ROOT / rel).read_bytes()).hexdigest() == digest, "Changed file: " + rel)
    check_log(read("logs/router2.log"), False)
    check_log(read("logs/router2.fault.log"), True)


if __name__ == "__main__":
    audit()
    print("PASS router2 audit | 12 upstream files | 6 seeds | 3 probes | 1 expected fault")
