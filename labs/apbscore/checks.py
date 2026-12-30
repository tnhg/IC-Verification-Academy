"""Validate raw Verilator runs, coverage union, APB trace and expected targeted failures."""
from hashlib import sha256
import json
from pathlib import Path
import re

from oracle import sweep, timeline
from runtime import ROOT, manifests

META = json.loads((ROOT / "source.json").read_bytes())
TESTS = {"reset_test": 14, "strb_test": 275, "irq_w1c_test": 214, "err_test": 205, "rand_test": 2002}
REGS = "CTRL STATUS INT_STAT SCRATCH DATA0 DATA1 DATA2 DATA3 ID".split()
BINS = [op+"_"+reg for reg in REGS for op in ("rd","wr")] + (
    "err_rd err_wr err_misaligned strb_full strb_single_byte strb_partial strb_none rd_with_wait_state "
    "back_to_back evt_during_w1c_clear evt_during_ctrl_write irq_asserted evt_while_disabled").split()
# variant -> (expected failure counts by test, digest of run bodies, digest of regression summary)
GROUPS = {
    "normal": ({}, "d0106716fcac9664cb77f11d5f4f95501cdb1b068463f5d0f51f404ec8840058",
               "d69e3c7354d25a8fc91ab462711045f195cacc189760a198e6931a7c01d73468"),
    "BUG_STRB": ({"strb_test":43, "irq_w1c_test":7, "rand_test":158},
                 "b312f3147091361e9f0d2482afcfe2f3b7b2ab8b627afd1e38f8f691bebc3322",
                 "90647bd2a3e316b87ce117f3e4c3b1615dec874367b18d852606b21bf3041f3d"),
    "BUG_W1C": ({"irq_w1c_test":44, "rand_test":411},
                "8d515798f095e9dba46ece4289ca934edd0f316b0df2442ec762bc74d74162d1",
                "72e50a3d6e1d9946cd41ce6a0ebf324bbc5ec300aa60b4e0b920e657f402cb5d")}
VERSIONS = {"verilator": "Verilator 5.048 2026-04-26 rev vUNKNOWN-built20260429",
            "z3": "Z3 version 4.13.3 - 64 bit", "g++": "x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0"}
PROBE = "verilator --binary --assert --timing -j 2 --top-module probe -MAKEFLAGS -s apb_regbank.sv apb_protocol_checker.sv probe.sv"
BUILD = "make -s build"
SWEEP = "./obj_dir/Vprobe +lines=176081"
TRACE = "./obj_dir/Vprobe +trace +lines=30"
SUMMARY = "PASS apbscore | 50/50 runs | transfers=27100 checks=132664 | 31/31 bins | seeded failures=3+2 | sweep=46732 | trace=13"
DETECTED = "DETECTED apbscore | AFTER tick=8 | READ_MISMATCH tick=9 | expected=11bb33dd actual=55667788"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def sources():
    check(digest((ROOT/"source.json").read_bytes()) == "75c7fe679bda4b1a899cdec014797b0b703bdab2b6b3c86f0087610ccd3c795a",
          "Source manifest changed")
    folder = ROOT / "vendor/apbscore"
    check(set(META["files"]) == {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()},
          "Incomplete or unexpected source tree")
    for path, sha in META["files"].items():
        data = (folder / path).read_bytes()
        check(digest(data) == sha, "Bad source: "+path)
        yield path, data


def mutate(data):
    old = b"slow_rdata_q <= data_q[data_idx];"
    new = b"slow_rdata_q <= data_q[data_idx ^ 2'b01];"
    check(data.count(old) == 1, "Missing mutation target")
    changed = data.replace(old, new)
    return changed, "MUTATION "+old.decode()+" -> "+new.decode()+" sha256="+digest(changed)


def configs(mode):
    suffix = "" if mode == "normal" else "_"+mode
    for test in TESTS:
        for seed in range(1, 11 if not suffix else 2):
            yield test, seed, f"runs/{test}_s{seed}{suffix}.log"


def regress(mode):
    return "./regress.sh 10" if mode == "normal" else "./regress.sh 1 "+mode


def report_body(out):
    before, sep, perf = out.partition("- Verilator: $finish at ")
    check(sep and re.fullmatch(r"\d+[a-z]+; walltime [0-9.]+ s; speed [0-9.]+ [a-z]+/s\n"
                               r"- Verilator: cpu [0-9.]+ s on 1 threads; allocated \d+ MB\n", perf),
          "Incomplete Verilator timing report")
    check(before.endswith("- S i m u l a t i o n   R e p o r t: Verilator 5.048 2026-04-26\n"),
          "Incomplete Verilator run")
    return before


def matrix(files):
    rows = ["variant,test,seed,result,xfers,checks,mismatches," + ",".join(BINS)]
    for mode, (bugs, body_hash, _) in GROUPS.items():
        union = set()
        bodies = {}
        total = 0
        for test, seed, name in configs(mode):
            out = files[name].decode("ascii")
            bodies[name] = report_body(out)
            check(out.startswith("[TB] running "+test+"\n"), name)
            hits = re.findall(r"^\[COV\] (\w+) +(\d+) *(<-- HOLE)?$", out, re.M)
            check([h[0] for h in hits] == BINS and all(bool(hole) == (n == "0") for _, n, hole in hits), name+" bins")
            numbers = [int(n) for _, n, _ in hits]
            covered = {k for k, n in zip(BINS, numbers) if n}
            union |= covered
            check(f"[COV] functional coverage (bin table): {len(covered)*100/31:.1f}%" in out, name+" coverage")
            xfers, checks, missing = map(int, re.findall(r"^\[SB\] [a-z ]+ : (\d+)$", out, re.M))
            check(xfers == TESTS[test] == sum(numbers[:20]) and numbers[20] <= numbers[18]+numbers[19],
                  name+" transaction accounting")
            check(numbers[25] == sum(numbers[8:16:2]) and sum(numbers[1:18:2]) == sum(numbers[21:25]),
                  name+" wait/strobe bins")
            check(missing == bugs.get(test, 0) and out.count("%Error") == min(10, missing)
                  and out.count("scoreboard.report_mismatch: [SB] cycle") == min(10, missing)
                  and out.count("[SB] further mismatches suppressed") == int(missing>10), name+" detections")
            status = "FAIL" if missing else "PASS"
            mark = f"FAILED : {test} ({missing} mismatches)" if missing else "PASSED : "+test
            check(f"[TB] *** TEST {mark} ***\n- ../tb/../tb/tb_top.sv:96: Verilog $finish\n" in out,
                  name+" final status")
            rows.append(",".join(map(str,[mode,test,seed,status,xfers,checks,missing]+numbers)))
            total += checks
        check(total == (132664 if mode == "normal" else 13400) and union == set(BINS), "Bad totals "+mode)
        check(digest("".join(bodies[n] for n in sorted(bodies)).encode()) == body_hash, "Changed reports "+mode)
    return ("\n".join(rows)+"\n").encode("ascii")


def vectors(plan):
    data = "".join(plan.lines).encode("ascii")
    return data, "VECTORS "+plan.summary()+" sha256="+digest(data)


def expected_trace(fault):
    rows = []
    count = 0
    for tick, line in enumerate(timeline().lines):
        rst,sel,en,wr,addr,data,strb,evt,ready,err,rd,irq = line.split()
        count += int(sel == en == ready == "1")
        actual = "55667788" if fault and tick == 9 else rd
        rows.append(f"TRACE tick={tick} rstn={rst} sel={sel} en={en} wr={wr} addr={addr} data={data} "
                    f"strb={int(strb,16):04b} evt={evt} ready={ready} err={err} rd={actual} irq={irq} expect={rd} count={count}")
        if ready == "0":
            rows.append(f"AFTER tick={tick} ready=1 rd="+("11bb33dd" if tick == 8 and not fault else "55667788"))
        if fault and tick == 9:
            return "\n".join(rows)+"\n" + (
                "[95000] %Fatal: probe.sv:40: Assertion failed in probe: READ_MISMATCH tick=9 addr=010 expected=11bb33dd actual=55667788\n"
                "%Error: probe.sv:40: Verilog $stop\nAborting...\n")
    return "\n".join(rows)+"\nPROBE PASS cycles=30 transfers=13 waits=2 errors=1\n"

def validate(log, fault, files):
    rows = iter(log.splitlines())

    def expect(line):
        check(next(rows,None) == line, "Expected "+line)

    def command(line, status=0):
        expect("")
        expect("$ "+line)
        body = []
        for row in rows:
            if row == "EXIT "+str(status):
                return "\n".join(body)+"\n"
            body.append(row)
        raise ValueError("Missing exit for "+line)

    def build(line):
        out = command(line)
        check(not re.search("warning|error|fatal",out,re.I) and out.count("V e r i l a t i o n   R e p o r t: "+VERSIONS["verilator"])==1
              and out.count("- Verilator: Built from ")==1 and out.count("- Verilator: Walltime ")==1,
              "Incomplete build "+line)

    expect(META["repo"]+" @ "+META["commit"])
    check(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?\+00:00",next(rows,"")), "Missing run date")
    debs,gcc = manifests()
    for name,spec in {**gcc,**debs}.items():
        expect("DEB "+name+" "+spec["sha256"])
    for tool,version in VERSIONS.items():
        text = command(tool+" --version")
        check(text.splitlines()[0]==version and not re.search("warning|error|fatal",text,re.I), "Wrong "+tool)
    if fault:
        expect(mutate(dict(sources())["rtl/apb_regbank.sv"])[1])
        check(not files, "Unexpected tables in a fault run")
    else:
        inventory = {name for m in GROUPS for _,_,name in configs(m)} | {"coverage.csv"}
        check(set(files)==inventory and matrix(files)==files["coverage.csv"], "Inconsistent coverage table")
        for mode,(_,_,summary_sha) in GROUPS.items():
            build(BUILD+("" if mode=="normal" else " BUG="+mode))
            out = command(regress(mode),int(mode!="normal"))
            check(digest(out.encode())==summary_sha,"Unexpected regression summary: "+mode)
        for test,seed,_ in configs("normal"):
            expect(f"REPLAY {test} {seed} EXIT 0 MATCH")
    build(PROBE)
    end = "- probe.sv:51: Verilog $finish\n- S i m u l a t i o n   R e p o r t: Verilator 5.048 2026-04-26\n"
    if not fault:
        expect(vectors(sweep())[1])
        check(report_body(command(SWEEP))=="PROBE PASS cycles=176081 transfers=46732 waits=16932 errors=8174\n"+end,
              "Sweep mismatch")
    expect(vectors(timeline())[1])
    value = command(TRACE,int(fault))
    check(value==expected_trace(True) if fault else report_body(value)==expected_trace(False)+end, "Trace mismatch")
    expect(DETECTED if fault else SUMMARY)
    check(next(rows,None) is None, "Unexpected tail")
