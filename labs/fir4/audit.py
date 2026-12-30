"""Offline evidence, source tree and classroom trace verification."""
import json
from pathlib import Path
from setup_tools import ROOT, META, RTL, MUT_SHA, digest, check, sources, mutate
from checks import validate, validate_full

LOGS = {"fir4.log", "fir4.fault.log", "rom.json", "full.log", "summary.log"}
CODE = {"setup_tools.py", "run.py", "viewer.py", "probe.sv", "mapping.py", "oracle.py", "checks.py", "source.json",
        "audit.py", "test_evidence.py"}
SIGN = CODE | {"logs/" + name for name in LOGS}


def summary(text):
    """A read-only selection for the browser. Preserve original line numbers."""
    keep = ("https://", "Python 3.", "UTC ", "Icarus", "Yosys 0.52", "$ ", "EXIT ", "PASS", "seed=", "SAT proof",
            "Induction step", "Golden ROM", "4096-word", "VCD ", "Half-power", "f/fs=", "SNAPSHOT", "GTKWave",
            "WINDOW", "Warnings: ", "MAP PASS", "Ran 8 tests", "OK", '  "direct":', '  "shiftadd":', "[2000765000]")
    return "".join(f"{n:05}  {s}\n" for n,s in enumerate(text.splitlines(),1) if s.startswith(keep))


def audit():
    files = sources()
    check(digest(mutate(files[RTL])) == MUT_SHA, "mutation")
    data = json.loads((ROOT/"index.json").read_bytes())
    item, = data
    check(item["id"] == "fir4" and item["command"] == "python labs/fir4/run.py fir4" and
          item["log"] == "logs/fir4.log" and type(item["passed"]) is int and item["passed"] == 3 and
          all(item[k] == META[k] for k in ("repo","commit","license")), "catalog attribution")
    menu = {x["path"] for x in item["files"]}
    check(len(menu) == len(item["files"]) and {"logs/fir4.log","logs/fir4.fault.log","logs/summary.log",
          "probe.sv","oracle.py","vendor/fir4/"+RTL} <= menu and
          all((ROOT/x).is_file() and ROOT in (ROOT/x).resolve().parents for x in menu), "missing source")
    board = ROOT.parents[1] / "research/round30/fir-board"
    copies = {"basys3_top.v":"revision/basys3_top.v", "LICENSE":"revision/LICENSE",
              "button_tb.sv":"button_tb.sv", "original.log":"reports/original/simulation.log",
              "revision.log":"reports/revision/simulation.log"}
    for dst,src in copies.items():
        check((ROOT/"board"/dst).read_bytes()==(board/src).read_bytes(), "changed classroom copy "+dst)
        check(dst=="LICENSE" or "board/"+dst in menu, "missing classroom link "+dst)
    hashes = json.loads((ROOT/"evidence.json").read_bytes())
    check(set(hashes) == SIGN and {x.name for x in (ROOT/"logs").iterdir()} == LOGS, "evidence inventory")
    for name,h in hashes.items():
        check(digest((ROOT/name).read_bytes()) == h, "Changed " + name)
    for name in ["fir4.log","fir4.fault.log","full.log"]:
        data = (ROOT/"logs"/name).read_text("utf8")
        body, status = data.strip().rsplit("\n",1)
        if name == "full.log":
            check(summary(data) == (ROOT/"logs/summary.log").read_text("utf8"), "unfaithful summary")
            check(status == validate_full(body, (ROOT/"logs/rom.json").read_bytes()), "full-verdict")
        else:
            check(status == validate(body, name == "fir4.fault.log"), "verdict " + name)
    return "PASS fir4 | 64 blobs + root tree | 3 quick targets | 47719 probe cycles | fault 3/7/8 | full regression, math SAT, protocol BMC/induction and ROM"


if __name__ == "__main__":
    print(audit())
