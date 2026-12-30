"""Offline checks. No simulation tools or network access are required."""
import json
import re

from probe import verify_probe
from run import log_path
from score import monitor_log, verify
from simulate import DUT_TESTS, NEGATIVE, PIN, ROOT, check_sources, digest, mutations, require


def evidence_names():
    yield from ("source.json", "run.py", "simulate.py", "score.py", "probe.py", "probe.sv")
    yield from ("logs/probe.log", "logs/directed.fault.mon")
    for name in DUT_TESTS:
        yield "logs/" + name[4:-5] + ".mon"
    for mode in ("clean", *mutations()):
        yield "logs/" + log_path(mode)


def archives():
    evidence = json.loads((ROOT/"evidence.json").read_bytes())
    require(set(evidence) == set(evidence_names()), "Evidence list changed")
    for rel, sha in evidence.items():
        path = ROOT / rel
        data = path.read_bytes()
        require(digest(data) == sha, "Changed evidence: " + rel)
        if rel.startswith("logs/"):
            require(not re.search(rb"[A-Za-z]:[/\\]|/proj/|/Users/|/home/|\.work/", data),
                    "Unexpected local path in " + rel)


def negative_test(fn, why):
    try:
        fn()
    except ValueError:
        return
    raise ValueError("Accepted tampered evidence: " + why)


def audit():
    archives()
    check_sources()
    entry, = json.loads((ROOT/"index.json").read_bytes())
    for key, value in dict(id="ttt", command="python labs/ttt/run.py ttt", passed=6,
                           log="logs/ttt.log", repo=PIN["repo"], license="MIT",
                           commit=PIN["commit"]).items():
        require(entry[key] == value, f"Index {key} changed")
    for file in entry["files"]:
        path = (ROOT / file["path"]).resolve()
        require(ROOT in path.parents and path.is_file(), "Missing link: " + file["path"])

    def log(name):
        return (ROOT / "logs" / name).read_text(encoding="utf8")

    main = log("ttt.log")
    baseline = verify("clean", main)
    for name in DUT_TESTS:
        require(monitor_log(main, name) == log(name[4:-5] + ".mon"), "Wrong monitor replay " + name)
    scan = log("probe.log")
    print(verify_probe(scan))
    hits = [0, 0]
    for mode in mutations():
        text = log(log_path(mode))
        result = list(verify(mode, text, baseline).values())
        for i, row in enumerate(result):
            hits[i] += bool(row["errors"])
        if mode == NEGATIVE:
            require(monitor_log(text, DUT_TESTS[1]) == log("directed.fault.mon"), "Wrong fault replay")
            require(result[0]["first"] == (
                "980000", "mismatch on pos=6 new_game=0 | x=001010100 o=000000011 turn=1 "
                "over=0 illegal=0 winner=0 -> turn got 1 exp 0; winner got 0 exp 1; game_over got 0 exp 1;"
            ), "Wrong anti-diagonal diagnosis")
        print(f"{mode} directed={result[0]['errors']} random={result[1]['errors']}")
    require(hits == [9, 6], "Wrong detection rates")

    # Modify strings only. These checks keep the parser separate from the hash test.
    for old, new in (("[MON] pos=4", "[MON] pos=3"), ("x=000010000", "x=000010001"),
                     ("548 checks", "547 checks"), ("100.0%", "99.9%"),
                     ("EXIT xsim 0", "EXIT xsim 1"), ("### END hello_test", "### END")):
        damaged = main.replace(old, new, 1)
        require(damaged != main, "Missing corruption target")
        negative_test(lambda: verify("clean", damaged), old)
    fault = log(log_path(NEGATIVE)).replace("winner got 0 exp 1", "winner got 0 exp 2")
    negative_test(lambda: verify(NEGATIVE, fault, baseline), "wrong first mismatch")
    negative_test(lambda: verify_probe(scan.replace("moves=175296", "moves=175295")), "incomplete probe")
    print("OK TTT 18 source files, 4 UVM tests + SV sanity + board scan, 18 mutation counts, 8 parser negatives")


if __name__ == "__main__":
    audit()
