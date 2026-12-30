"""Offline review for the directed scripts and independent, edge-by-edge probes."""
from functools import lru_cache
import re
from zipfile import ZipFile

from runtime import VERSION, ARCHIVES, base
from suite import META, PROBE, check, sha
from oracle import CONFIGS, timeline, sweep

TESTS = ("single_beat multi_beat fifo_empty fifo_full input_backpressure credit_exhaustion "
         "credit_replenishment simultaneous_io reset_active_packet long_packet_sequences fifo_depths ordering_preservation").split()
DEPTH = {"directed":8,"regression_default":8,"regression_depth1":1,"regression_depth3":3}
VCD = {8:"b24411d6bec002c56caf732034d62fad299e3790a968e3694427a27e5113be93",
       1:"6faeb9bb6688baf48633693fd915423ef2d5027ca1ac9b781b47198e5a82ca16",
       3:"74936d0a6e396987f3101d570b21079eb43f2515c12f5ca4984ffd8ef2ec0e14"}
BUG = "MUTATION hold read pointer on full swap sha256=46669c17ae25b5ed5a917c507658dbeb6ade15651e6626f7933305bb65a54aff"
SUMMARY = "PASS credit | 14 directed scenarios | 4 profiles 180328 cycles | timeline in=8 sent=7 flushed=1"
DETECTED = "DETECTED credit | AFTER tick=8 | BEAT_MISMATCH tick=9 expected=000000b2/7/1 actual=000000c2/1/1"
VERSION_MARK = "- S i m u l a t i o n   R e p o r t: Verilator 5.052 2026-09-05"
RTL = META["files"]["rtl/credit_bridge.sv"]


def clean(text, tag):
    check(not re.search(r"(?i)(%error|%warning|%fatal|error:|fatal:|warning:|failed|failure|skipped|aborting)",text),
          "Unexpected diagnostic "+tag)


def header(rows):
    expect(rows,META["repo"]+" @ "+META["commit"])
    check(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?\+00:00",next(rows,"")), "Missing UTC timestamp")
    packages,gcc = base().manifests()
    for name,spec in {**gcc,**packages}.items():
        expect(rows,"DEB "+name+" "+spec["sha256"])
    for name,(_,rev,hash_) in ARCHIVES.items():
        expect(rows,"ZIP "+name+" "+rev+" "+hash_)
    expect(rows,"verilator "+VERSION)
    expect(rows,"verilator_coverage "+VERSION)
    expect(rows,"z3 Z3 version 4.13.3 - 64 bit")
    expect(rows,"g++ x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0")


def expect(rows, line):
    check(next(rows,None)==line,"Expected "+str(line))


def directed(z):
    def text(path):
        data = z.read(path).decode("utf8")
        clean(data,path)
        return data

    lint = text("console/lint.log")
    check(lint.count("--lint-only --Wall --Werror-WIDTH")==2 and lint.count(VERSION)==2, "Lint tools")
    check(all("--top-module "+k in lint for k in ("credit_bridge ","creditbridge_assertions ")), "Missing lint target")
    expected = []
    for name, depth in DEPTH.items():
        log = text(name+".log")
        selected = TESTS if depth==8 else ["fifo_depths"]
        subset = []
        for test in selected:
            subset += [f"[RUN ] {test} (FIFO_DEPTH={depth})","[PASS] "+test]
        subset.append(f"SUMMARY: {len(selected)}/{len(selected)} directed scenarios PASSED")
        check([s for s in log.splitlines() if s.startswith(("[RUN ]","[PASS]","SUMMARY:"))]==subset and
              log.count(VERSION_MARK)==1 and log.count("tb_credit_bridge.sv:348: Verilog $finish")==1, "Incomplete "+name)
        check(sha(z.read(name+".vcd"))==VCD[depth],"Unexpected VCD "+name)
        cmd = text(name+".command.txt")
        check(VERSION in cmd and "rtl_sha256: "+RTL in cmd and "--binary --assert --timing --trace" in cmd
              and f"-GFIFO_DEPTH={depth}" in cmd and log in text("console/"+("test" if name=="directed" else "regression")+".log"),
              "Bad command "+name)
        expected += subset
    return expected


@lru_cache(maxsize=4)
def sweep_info(profile):
    plan = sweep(profile)
    return plan.summary(),len(plan.rows),sha("".join(plan.rows).encode("ascii"))


def trace(plan, fault):
    q,available = [],0
    blank = "00000000/0/0"
    for tick,line in enumerate(plan.rows):
        fields = line.split()
        rst,valid,ret = map(int,(fields[0],fields[1],fields[5]))
        beat = "/".join(fields[2:5])
        send = int(not rst and bool(available and q))
        ready = int(len(q)<3 or send)
        push = int(valid and ready and not rst)
        actual = (q[0] if send else blank) if not (fault and tick==9) else "000000c2/1/1"
        yield (f"TRACE tick={tick} rst={rst} valid={valid} ready={ready} in={beat} ret={ret} credits={available} "
               f"push={push} send={send} out={actual} level={len(q)}")
        if fault and tick==9:
            yield "[95] %Fatal: probe.sv:56: Assertion failed in probe.p0: BEAT_MISMATCH tick=9 expected=000000b2/7/1 actual=000000c2/1/1"
            yield "%Error: probe.sv:56: Verilog $stop"
            yield "Aborting..."
            yield "EXIT 1"
            return
        if rst:
            q,available = [],2
        else:
            if send:
                q.pop(0)
            if push:
                q.append(beat)
            available += ret-send
        link = int(bool(q and available))
        head = q[0] if link else blank
        if fault and tick==8:
            head = "000000c2/1/1"
        yield f"AFTER tick={tick} credits={available} level={len(q)} link={link} head={head}"


def completed(rows, profile, summary):
    expect(rows,f"PROBE PASS profile={profile} "+summary)
    expect(rows,"- probe.sv:79: Verilog $finish")
    expect(rows,VERSION_MARK)
    check(re.fullmatch(r"- Verilator: \$finish at \d+[a-z]+; walltime [0-9.]+ s; speed [0-9.]+ [a-z]+/s",next(rows,"")),
          "Missing finish")
    check(re.fullmatch(r"- Verilator: cpu [0-9.]+ s on 1 threads; allocated [0-9]+ MB",next(rows,"")), "Missing CPU time")
    expect(rows,"EXIT 0")


def verify(folder, text, fault=False):
    rows = iter(text.splitlines())
    header(rows)
    if fault:
        expect(rows,BUG)
    else:
        for target in ("lint","test","regression"):
            expect(rows,"$ make "+target)
            expect(rows,"EXIT 0")
        with ZipFile(folder/"directed.zip") as z:
            for line in directed(z):
                expect(rows,line)
    expect(rows,"$ "+" ".join(PROBE))
    expect(rows,"- V e r i l a t i o n   R e p o r t: "+VERSION)
    for title in ("Built from ","Walltime "):
        row = next(rows,"")
        check(row.startswith("- Verilator: "+title),"Incomplete probe compilation")
        clean(row,"compile")
    expect(rows,"EXIT 0")
    if not fault:
        for profile in range(len(CONFIGS)):
            summary, length, fingerprint = sweep_info(profile)
            expect(rows,"ORACLE "+summary+" "+fingerprint)
            expect(rows,f"$ ./obj_dir/Vprobe +profile={profile} +length={length}")
            completed(rows,profile,summary)
    plan = timeline()
    expect(rows,"TIMELINE "+plan.summary()+" "+sha("".join(plan.rows).encode("ascii")))
    expect(rows,"$ ./obj_dir/Vprobe +profile=0 +length=20 +trace")
    for line in trace(plan,fault):
        expect(rows,line)
    if not fault:
        completed(rows,0,plan.summary())
    check(next(rows,None) is None,"Unexpected simulation tail")
    return DETECTED if fault else SUMMARY
