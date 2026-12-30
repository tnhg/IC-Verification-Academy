"""Regenerate independent plans and verify every archived run without launching a simulator."""
from datetime import datetime, timedelta
from hashlib import sha256
import json

from checks import (ROOT, META, IV, VVP, VERILATOR, BUILD, PLAY, COMPILE, TIMED, SUMMARY, DETECTED,
                    MUTATE, require, upstream, sources, check_trace, check_positions, result)
from vectors import PLANS
from witness import verify as verify_witness


def read(name):
    return (ROOT/name).read_text("utf-8")


def validate(text, fault=False, positions=None):
    header, stamp, body = text.split("\n",2)
    require(header==f"{META['repo']} @ {META['commit']}", "Wrong version")
    require(datetime.fromisoformat(stamp).utcoffset()==timedelta(0), "Wrong timestamp")

    def consume(expected):
        nonlocal body
        require(body.startswith(expected), "Missing "+expected.lstrip().splitlines()[0][:82])
        body=body[len(expected):]

    def command(line, output=""):
        consume(f"\n$ {line}\n{output}EXIT 0\n")

    if not fault:
        packages=json.loads((ROOT.parent/"nmea/packages.json").read_bytes())
        require(len(packages)==6,"Incomplete Verilator bundle")
        for name,spec in packages.items():
            consume(f"DEB {name} {spec['sha256']}\n")
    consume(IV+"\n"+VVP+"\n")
    if not fault:
        command("verilator --version",VERILATOR+"\n")
        consume("\n$ make test\n")
        positive,body=body.split("EXIT 0\n",1)
        upstream(positive)
        command("make mutate",MUTATE)
        for i in range(1,5):
            consume(f"BEGIN BUG_{i}\n")
            raw,body=body.split(f"END BUG_{i}\n",1)
            upstream(raw,i)
        command("make lint")
        for factory in PLANS:
            plan=factory()
            consume(plan.stamp+"\n")
            command(BUILD.format(plan.depth))
            command(PLAY.format(plan.cycles),result(plan))
            if plan.depth==4:
                matrix=(ROOT/"logs/positions.txt").read_bytes() if positions is None else positions
                consume(check_positions(matrix,plan)+"\n")
    command(COMPILE.format("-DBUG_4 " if fault else ""))
    consume("\n$ "+TIMED+"\n")
    end=f"EXIT {int(fault)}\n{DETECTED if fault else SUMMARY}\n"
    require(body.endswith(end),"Bad exit or verdict")
    check_trace(body[:-len(end)],fault)


def audit():
    tree=dict(sources())
    require(b"Copyright (c) 2026 sindhelohitaksh" in tree["LICENSE"] and
            b"MIT License" in tree["LICENSE"] and all(
                gate in tree[".github/workflows/test.yml"] for gate in (b"make test",b"make mutate",b"make lint")),
            "Wrong license or upstream workflow")
    entry,=json.loads(read("index.json"))
    require(all(entry[k]==META[k] for k in ("repo","commit","license")) and
            entry["id"]=="syncfifo" and entry["passed"]==14 and
            entry["command"]=="python labs/syncfifo/run.py syncfifo" and
            entry["log"]=="logs/syncfifo.log","Project fields")
    require(all((ROOT/f["path"]).is_file() for f in entry["files"]) and
            any(f["path"]=="logs/syncfifo.fault.log" for f in entry["files"]), "Missing study file")
    manifest=json.loads(read("evidence.json"))
    require(set(manifest)=={"witness.py","witness.sv","logs/witness.log","run.py","source.json","checks.py","vectors.py","timeline.sv","replay.sv",
                            "logs/syncfifo.log","logs/syncfifo.fault.log","logs/positions.txt"}, "Bad inventory")
    for rel,digest in manifest.items():
        require(sha256((ROOT/rel).read_bytes()).hexdigest()==digest,"Changed evidence: "+rel)
    verify_witness(read("logs/witness.log"))
    validate(read("logs/syncfifo.log"))
    validate(read("logs/syncfifo.fault.log"),True)
    print("OK syncfifo | 13 originals | 10 groups | 4 mutations | 16807 histories | 320 positions | BUG_4 at tick 9 | 1280 witness edges")


if __name__=="__main__":
    audit()
