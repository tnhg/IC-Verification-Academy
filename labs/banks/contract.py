"""Pinned repository and fixed run commands shared by the runner and auditor."""
from hashlib import sha256
import json
from runtime import ROOT

META=json.loads((ROOT/"source.json").read_bytes())
VENDOR=ROOT/"vendor/banks"
LINT="make lint"
SMOKE="make smoke J=4"
FAULT="python3 scripts/sim.py --cfg 4x4 --test T4_RespStallTest --seed 1 --bug BUG_READY_NO_STALL --items 60"
SINGLE="make sim CFG=4x4 TEST=T10_RandomTest SEED=7"
WAVES="make waves CFG=4x4 TEST=T3_SameBankConflictTest SEED=1"
REGRESS="make regress SEEDS=100 J=5"
MUTATE="make mutate"
COVER="make cov CFG=4x4"
FORMAL="make formal-full"
SYNTH="make synth"
COMMANDS={
    "banks":[LINT,SMOKE],
    "banks.fault":[FAULT],
    "banks.full":[LINT,SINGLE,REGRESS,MUTATE,COVER,WAVES,"make plot","z3 --version","yosys-abc -c version",FORMAL,"yosys -V",SYNTH]
}
DISPLAY={
    "banks":{"smoke.md":"results/regression/smoke/summary.md",
             "T3.log":"results/regression/smoke/runs/4x4__T3_SameBankConflictTest__1/sim.log"},
    "banks.fault":{"T4.fault.log":"results/runs/4x4_T4_RespStallTest_1/sim.log"},
    "banks.full":{"study.md":"docs/conflict_study.md","full.md":"results/regression/full/summary.md","mutation.md":"results/mutation/summary.md",
                  "coverage.md":"results/code_coverage/4x4/summary.md","synth.md":"synth/results.md",
                  "cover.log":"formal/rr_arbiter_cover/logfile.txt"}
}


def check(value,why):
    if not value:
        raise ValueError(why)


def sha(data):
    return sha256(data).hexdigest()


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="1790caad04bf79abe82e30ca34ccce38ca5412e2c9997bfec5520a7f67f703b9",
          "Source manifest changed")
    files={p.relative_to(VENDOR).as_posix():p.read_bytes() for p in VENDOR.rglob("*") if p.is_file()}
    check(len(files)==56 and {name:sha(raw) for name,raw in files.items()}==META["files"],"Upstream sources")
    check(b"MIT License" in files["LICENSE"] and b"2026 Om Prajapati" in files["LICENSE"],"License")
    return files


def compile_cmd(fault):
    define=" -DBUG_READY_NO_STALL" if fault else ""
    rtl=" ".join(sorted(p for p in META["files"] if p.startswith("rtl/") and p.endswith(".sv")))
    return ("verilator --binary --timing --timescale 1ns/1ps --top-module probe -j 4"+define+" "+rtl+" probe.sv")
