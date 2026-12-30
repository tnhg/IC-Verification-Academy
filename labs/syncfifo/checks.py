"""Validate every archived gate, including the upstream negative runs."""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "vendor/syncfifo"
META = json.loads((ROOT/"source.json").read_bytes())
MANIFEST = "92a2d7295fd758ee224a2dc6f74a7674d1acd6cec9c461af7b3a1d263927a0cf"
IV = "Icarus Verilog version 12.0 (stable) ()"
VVP = "Icarus Verilog runtime version 12.0 (stable) ()"
VERILATOR = "Verilator 5.020 2024-01-01 rev (Debian 5.020-1)"
COUNTS = [28103, 20902, 76304, 40274]
FINISH = "tb/tb_sync_fifo.v:430: $finish called at 203036000 (1ps)"
HASHES = [
    "b2e952ca3e41ea565a42a0b6a8e7e566e1b3906ff6b303e12d852ddb78ce9ae2",
    "4202deebf0a8b9be9b8cac78fe326b01b4ae36102d213fa1e875e5d1d0fdb73e",
    "c175c1441317f46b2481b221a8b572160e010250fe9272734448e2b72feec74d",
    "e7920c69bc761869b30701a59330144b102aa1eddf6b7d1b2501eda28059d4c1",
    "e06689d58825d0d47246007bc7721b40279b828808bb7a1492303ae1f7b2c196"
]
MUTATE = "".join(f"=== Mutation: BUG_{i} ===\nCAUGHT BUG_{i}: TEST FAILED: {n} errors (seed=1)\n"
                 for i,n in enumerate(COUNTS,1))+"All 4 mutations caught.\n"
BUILD = "iverilog -g2012 -Wall -s replay -Preplay.DEPTH={0} -o replay.vvp rtl/sync_fifo.v replay.sv"
PLAY = "vvp -N replay.vvp +STEPS={0}"
COMPILE = "iverilog -g2012 -Wall {0}-s timeline -o timeline.vvp rtl/sync_fifo.v timeline.sv"
TIMED = "vvp -N timeline.vvp"
SUMMARY = "PASS syncfifo | 10 upstream groups | 4 independent probes | 4 upstream mutations caught"
FAILURE = "QUEUE_MISMATCH tick=9 expected_count=3 got_count=4 expected_data=c3 got_data=b2"
DETECTED = "DETECTED syncfifo | "+FAILURE
ACTIONS = [(0,1,1,255),(1,1,1,0xa1),(1,1,0,0xb2),(1,1,0,0xc3),(1,1,0,0xd4),
           (1,1,0,0xee),(1,1,1,0xe5),(1,1,0,0xe5),(1,0,1,0),(1,1,1,0xf6),
           (1,1,1,7),(1,1,1,0x18),*[(1,0,1,0)]*4,(1,1,0,0x29),(0,1,1,0x3a),(1,0,0,0)]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sources():
    require(sha256((ROOT/"source.json").read_bytes()).hexdigest()==MANIFEST, "Wrong manifest")
    names = {p.relative_to(BASE).as_posix() for p in BASE.rglob("*") if p.is_file()}
    require(names==set(META["files"]) and len(names)==13, "Incomplete source snapshot")
    for name,digest in META["files"].items():
        p = BASE/name
        require(BASE.resolve() in p.resolve().parents and not p.is_symlink(), "Invalid path")
        data = p.read_bytes()
        require(sha256(data).hexdigest()==digest, "Upstream change: "+name)
        yield name,data


def upstream(text, bug=0):
    require(sha256(text.encode()).hexdigest()==HASHES[bug],"Unexpected upstream transcript")
    flags = re.findall(r"(?m)^\[(PASS|FAIL)\] T(\d+) ",text)
    require([i for state,i in flags]==[str(k) for k in range(1,11)],"Missing group")
    require(not re.search(r"(?i)timeout|\bwarning\b|FATAL:|simulator exited",text),"Diagnostic")
    if bug:
        errors = sum(int(n) for n in re.findall(r"(?m)^\[FAIL\].* \((\d+) errors\)$",text))
        require(text.count("FIRST MISMATCH @")==1 and errors==COUNTS[bug-1] and
                f"TEST FAILED: {errors} errors (seed=1)\n{FINISH}\n" in text,"Mutation mismatch")
    else:
        require(all(state=="PASS" for state,_ in flags) and text.endswith("TEST PASSED\n"+FINISH+"\n"),
                "Incomplete regression")


def check_positions(data,plan):
    require(data==plan.observations, "Depth-4 matrix differs")
    rows = [row.split() for row in data.decode("ascii").splitlines()]
    require(len(rows)==320 and len({(rp,n,bits) for rp,wp,n,bits,*_ in rows})==320, "Matrix coverage")
    return f"POSITIONS PASS rows=320 sha256={sha256(data).hexdigest()}"


def result(plan):
    return f"{plan.result}\nreplay.sv:59: $finish called at {1000*(10*plan.cycles+6)} (1ps)\n"


def check_trace(text, fault):
    # Reconstruct logical data order by pin-level operations. Track raw RAM
    # separately: reset invalidates live entries, but does not erase the four cells.
    rows=text.splitlines(keepends=True)
    steps=10 if fault else len(ACTIONS)
    require(len(rows)==steps*2+2,"Unexpected timeline length")
    q, mem = [], ["xx"]*4
    wp=rp=out=0

    def state():
        return (f"count={len(q)} full={int(len(q)==4)} empty={int(not q)} "
                f"dout={out:02x} wp={wp} rp={rp}")

    for t,(rst_n,w,r,data) in enumerate(ACTIONS[:steps]):
        before=f"TRACE tick={t} rst_n={rst_n} wr={w} rd={r} din={data:02x} {state()}\n"
        require(rows[2*t]==before,f"Bad controls at tick {t}")
        push=w and len(q)<4
        pop=r and bool(q)
        if not rst_n:
            q.clear()
            wp=rp=out=0
        else:
            if pop and not (fault and push):
                out=q.pop(0)
                rp=(rp+1)%8
            if push:
                mem[wp%4]=f"{data:02x}"
                wp=(wp+1)%8
                q.append(data)
        cells=" ".join(f"m{k}={v}" for k,v in enumerate(mem))
        require(rows[2*t+1]==f"AFTER tick={t} {state()} {cells}\n", f"Bad after-edge tick {t}")
    ending = (f"FATAL: timeline.sv:51: {FAILURE}\n       Time: 106000  Scope: timeline.step\n" if fault else
              "TIMELINE PASS ticks=19 writes=9 reads=8 reset_drops=1\ntimeline.sv:78: $finish called at 196000 (1ps)\n")
    require("".join(rows[-2:])==ending, "Wrong final check")
