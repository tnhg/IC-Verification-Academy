"""Offline and runtime checks. No imports from the pinned repository."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT/"vendor/cdcbus"
META = json.loads((ROOT/"source.json").read_bytes())
VERSION = "Verilator 5.048 2026-04-26 rev vUNKNOWN-built20260429"
IV = "Icarus Verilog version 12.0 (stable) ()"
VVP = "Icarus Verilog runtime version 12.0 (stable) ()"
PROBE = "iverilog -g2012 -s probe -o probe.vvp rtl/twoflop_sync.sv rtl/req_ack_sync.sv probe.sv"
GUARD = "iverilog -g2012 -s guard -o guard.vvp rtl/twoflop_sync.sv rtl/broken_direct_bus.sv rtl/gray_async_fifo.sv guard.sv"
TIMELINE = "vvp probe.vvp +sp=6 +dp=10 +phase=4 +words=2 +trace"
CONFIGS = [(s,d,p) for s,d in [(6,10),(10,6),(8,8),(2,18),(18,2)] for p in range(1,d+1)]
RESULTS = {
    "./obj_dir/sim_v": [38,16,18,0,18,36,34,0,54,52,18,52],
    "vvp sim_iv": [0,36,0,18,56,52,35,22,72,52,37,34],
}
REPLICAS = 5
SUMMARY = "PASS cdcbus | 12 positive checks | make test 25/25 | 280 repeat runs | 44 handshake profiles | 48 queue profiles"
DETECTED = "DETECTED cdcbus | EARLY_IDLE tick=11 ns=57 | DELIVERY tick=18 ns=84 | accepted=2 delivered=1"
FLAG = "FLAG EARLY_IDLE tick=11 ns=57 expected=1 busy=0"
ERROR = "FATAL: probe.sv:70: DELIVERY tick=18 ns=84 word=b2 expected=1 recv=0 accepted=2 delivered=1"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="daf0d3458d891acb9ca7b07cb8af0eaac840a7f1eba526e68d52416902590a08","Source manifest")
    files = {p.relative_to(VENDOR).as_posix():p.read_bytes() for p in VENDOR.rglob("*") if p.is_file()}
    check(len(files)==13 and {n:sha(raw) for n,raw in files.items()}==META["files"],"Unpinned source")
    check(b"MIT License" in files["LICENSE"] and b"2026 Sarah Lakzit" in files["LICENSE"],"License")
    return files


def mutation(raw):
    old = b"state <= S_WAIT_LO;"
    check(raw.count(old)==1,"Unexpected number of mutation sites")
    return raw.replace(old,b"state <= S_IDLE; busy <= 1'b0;")


def make_checks():
    items = ["verilator lint rtl/"+x+".sv" for x in
             ["twoflop_sync","gray_async_fifo","broken_binary_fifo","req_ack_sync","broken_direct_bus"]]
    items.extend(["verilator build","icarus build"])
    for sim in ["verilator","icarus"]:
        items.extend([sim+": 2-flop synchronizer clean (200 toggles)",
                      sim+": req/ack handshake 400/400 in order, zero errors"])
        items.extend(f"{sim}: gray FIFO seed={i} 400/400, zero errors" for i in (3,7,11,19))
    for sim in ["verilator","icarus"]:
        items.extend([sim+": direct bus crossing CAUGHT (torn multi-bit samples)",
                      sim+": binary-pointer FIFO CAUGHT on 10/12 seeds (intermittent: passed 2)"])
    items.extend(["identical gray-FIFO verdict on both simulators","identical binary-FIFO verdict on both simulators"])
    return ["python3 verification/test_p15.py"] + ["[PASS] "+s for s in items] + [
        "","25/25 checks passed.","All Project 15 tests passed."]


def commands():
    for sim in RESULTS:
        for mode in range(5):
            seeds = list(range(1,13))+[19] if mode==3 else range(1,13) if mode==4 else [7]
            for seed in seeds:
                yield sim,mode,seed,f"{sim} +MODE={mode} +SEED={seed}"


def verdict(sim,mode,seed):
    errors = RESULTS[sim][seed-1] if mode==4 else 400 if mode==2 else 0
    result = "FAIL" if errors else "PASS"
    count = "errors="+str(errors) if errors else "toggles=200" if mode==0 else "transfers=400"
    return f"CDC_RESULT: {result} mode={mode} seed={seed} {count}"


def blocks(text):
    rows = text.splitlines()
    i = 0
    while i<len(rows):
        check(rows[i].startswith("$ "),"Missing command: "+rows[i])
        command = rows[i][2:]
        j = i+1
        while j<len(rows) and not rows[j].startswith("EXIT "):
            j+=1
        check(j<len(rows),"Missing return code: "+command)
        yield command,rows[i+1:j],rows[j]
        i=j+1


def take(it, command, code=0):
    cmd,rows,rc = next(it,("",[],""))
    check(cmd==command and rc=="EXIT "+str(code),"Wrong command or return code for "+command)
    return rows


def upstream(raw):
    check(not re.search(r"\[FAIL\]|%Error|TIMEOUT|global timeout|MISMATCH|SYNC-LAG|: warning:|: error:",raw,re.I),
          "Unexpected upstream diagnostic")
    steps = blocks(raw)
    check(take(steps,"make test")==make_checks(),"Original test outcomes")
    for cmd, expected, sim in [
        ("make lint",{"MULTITOP":1,"WIDTHEXPAND":8},None),
        ("make verilator",{"WIDTHEXPAND":13,"WIDTHTRUNC":3,"ZERODLY":1},"./obj_dir/sim_v"),
        ("make icarus",{},"vvp sim_iv")]:
        rows = take(steps,cmd)
        warnings = [r.split(":",1)[0][9:] for r in rows if r.startswith("%Warning-")]
        check({w:warnings.count(w) for w in warnings}==expected,cmd+" warnings")
        if sim:
            check([r for r in rows if r.startswith("CDC_RESULT:")]==[verdict(sim,m,7) for m in range(5)],cmd)
    for sim,mode,seed,cmd in commands():
        observed = None
        for rep in range(REPLICAS):
            rows = take(steps,cmd)
            # Ignore only the Verilator wall-time/performance footer.
            content = [r for r in rows if not r.startswith("- ")]
            check(observed in (None,content),"Non-repeatable "+cmd)
            observed = content
        want = verdict(sim,mode,seed)
        check([r for r in observed if r.startswith("CDC_RESULT:")]==[want],cmd)
        errors = [r for r in observed if r.startswith(("TORN ","LOSS/DUP ","PHANTOM "))]
        if mode==2:
            check(errors and all(r.startswith("TORN exp=") for r in errors),cmd)
        elif mode==4 and "FAIL" in want:
            want_loss=([6,0,2,0,2,4,2,0,6,4,2,4] if sim.startswith("./") else [0,4,0,2,6,4,3,6,6,4,5,2])[seed-1]
            check(sum(r.startswith("LOSS/DUP exp=") for r in errors)==want_loss and
                  any(r.startswith("PHANTOM read #401:") for r in errors),cmd)
        else:
            check(not errors,"False positive on "+cmd)
    check(next(steps,None) is None,"Extra upstream command")


def schedule(s,d,p):
    # Count strictly later edges with integer arithmetic; no sampled RTL taps.
    t = ((11//s)+1)*s+s//2
    launch = t
    forms = [(d,p),(s,s//2)]*2
    for i in range(256):
        if i:
            t+=s
        for period,offset in forms:
            t=offset+((t-offset)//period+3)*period
    src = set(range(launch,t+1,s))
    dst = set(range(p,t+1,d)) & set(range(launch,t+1))
    return f"PROBE PASS sp={s} dp={d} phase={p} words=256 received=256 collisions={len(src&dst)} ticks={len(src|dst)} ns={t}"


def trace(fault):
    # Independent intervals for one specific phase plan. TRACE is pre-edge;
    # AFTER includes the edge at ns=t. Neither depends on RTL state numbers.
    times = sorted(set(range(15,190,6)) | set(range(24,190,10)))
    for tick,t in enumerate(times[:19 if fault else 47]):
        edge = "S" if t%6==3 else "D"
        send = 12<t<18 or (60<t<66 if fault else 102<t<108)
        din = "a1" if send and t<18 else "b2" if send else "00"
        for phase in ("TRACE","AFTER"):
            x = t-(phase=="TRACE")
            a = (15<=x<57)
            b = (63<=x<69) if fault else (105<=x<147)
            busy = a or b if fault else (15<=x<99 or 105<=x<189)
            q1 = x>=24 and x<74 if fault else (24<=x<64 or 114<=x<154)
            q2 = x>=34 and x<84 if fault else (34<=x<74 or 124<=x<164)
            hold = "b2" if x>=(63 if fault else 105) else "a1" if x>=15 else "00"
            recv = 44<=x<54 or 134<=x<144
            dout = "b2" if x>=134 else "a1" if x>=44 else "00"
            ack = 44<=x<(94 if fault else 84) or 134<=x<174
            a1 = 45<=x<87 or 135<=x<177
            a2 = 51<=x<93 or 141<=x<183
            yield (f"{phase} tick={tick} ns={t} edge={edge} send={int(send)} din={din} busy={int(busy)} "
                   f"req={int(a or b)} q1={int(q1)} q2={int(q2)} hold={hold} recv={int(recv)} dout={dout} "
                   f"ack={int(ack)} a1={int(a1)} a2={int(a2)}")
        if fault and tick==11:
            yield FLAG
    if fault:
        yield ERROR
        yield "       Time: 84100  Scope: probe"
    else:
        yield "PROBE PASS sp=6 dp=10 phase=4 words=2 received=2 collisions=0 ticks=47 ns=189"
        yield "probe.sv:83: $finish called at 189100 (1ps)"


def guard(rows):
    check(rows[:3]==["LEVEL PASS transitions=256 latency=2",
                     "TORN_EXAMPLE old=07 new=08 mask=07 received=0f",
                     "TORN PASS masks=256 mixed=224 old_or_new=32"],"Level or torn data")
    for i in range(48):
        cfg,w=divmod(i,16)
        r=(w>>2)|((w&3)<<2)
        pattern=rf"QUEUE cfg={cfg} wmask={w:x} rmask={r:x} put=256 get=256 full_stop=[1-9]\d* empty_stop=[1-9]\d*"
        check(re.fullmatch(pattern,rows[i+3]),"Gray queue profile "+str(i))
    check(rows[51:]==["GUARD PASS queue_profiles=48 writes=12288 reads=12288",
                      "guard.sv:102: $finish called at 270947000 (1ps)"],"Gray queue summary")


def validate(folder,text,fault):
    head,body = text.split("BEGIN RUN\n")
    rows = head.splitlines()
    check(rows[0]==META["repo"]+" @ "+META["commit"] and IV in rows and VVP in rows,"Source or simulator")
    steps = blocks(body)
    if fault:
        check(rows[-1]=="MUTATION EARLY_IDLE sha256="+sha(mutation(sources()["rtl/req_ack_sync.sv"])),"Fault source")
    else:
        raw = (folder/"upstream.log").read_bytes()
        check(rows[-1]=="UPSTREAM sha256="+sha(raw) and VERSION in rows and "Python 3.11.13" in rows,
              "Upstream log or tools")
        upstream(raw.decode("utf8"))
        check(take(steps,"make test (summary)")==make_checks(),"make summary")
        check(not take(steps,GUARD),"guard compilation")
        guard(take(steps,"vvp guard.vvp"))
    check(not take(steps,PROBE),"probe compilation")
    if not fault:
        for s,d,p in CONFIGS:
            run=take(steps,f"vvp probe.vvp +sp={s} +dp={d} +phase={p} +words=256")
            expected=schedule(s,d,p)
            ns=expected.split(" ns=")[-1]
            check(run==[expected,"probe.sv:83: $finish called at "+ns+"100 (1ps)"],expected)
    check(take(steps,TIMELINE,int(fault))==list(trace(fault)),"Unexpected trace")
    check(next(steps,None) is None,"Extra steps")
    return DETECTED if fault else SUMMARY
