"""Run one or all SV predictions using clean, separate XSim snapshots."""
from __future__ import annotations

import argparse
import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / ".build"
COMMANDS = [
    ("xvlog", "-sv", "exercise.sv"),
    ("xelab", "-timescale", "1ns/1ps", "-mt", "off", "experiment", "-s", "sim"),
    ("xsim", "sim", "-sv_seed", "1", "-runall"),
]


def require(ok, why):
    if not ok:
        raise ValueError(why)


MISO_QUESTIONS=("miso-release","miso-share")


def spi_rtl(work=None):
    """Stage exactly the three unchanged modules used by the upstream top."""
    ref=next(p/"labs/spislave" for p in ROOT.parents if (p/"labs/spislave/source.json").is_file())
    manifest=(ref/"source.json").read_bytes()
    require(hashlib.sha256(manifest).hexdigest()=="f0b4b8c9f4de71883f0a8696b202c434f8d26aab2d08f4bfddd92ad469411356",
            "SPI source manifest")
    meta=json.loads(manifest)
    records=["DUT "+meta["repo"]+" @ "+meta["commit"]]
    for name in ("spi_slave.v","spi_regs.v","baby_spi_top.v"):
        key="rtl/"+name
        data=(ref/"vendor/spislave"/key).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        require(digest==meta["files"][key],"SPI RTL changed "+name)
        if work is not None:
            (Path(work)/name).write_bytes(data)
        records.append(f"RTL {digest} {key}")
    return "\n".join(records)+"\n"


def check_miso(entry,log):
    """Reconstruct the selected sample times and the 4-state driver resolution."""
    require(log.split("\n",1)[1].startswith(spi_rtl()+"\n$ xvlog -sv exercise.sv\n"),"SPI log inputs")
    require(re.findall(r"^\$ (.+)",log,re.M)==[" ".join(c) for c in COMMANDS] and
            re.findall(r"^INFO: \[VRFC 10-311\] analyzing module (\w+)$",log,re.M)==
            ["spi_slave","spi_regs","baby_spi_top","experiment"] and
            re.findall(r"^Compiling module work\.(\w+)$",log,re.M)==
            ["spi_slave_default","spi_regs","baby_spi_top","experiment"] and
            log.count("Built simulation snapshot sim")==1 and
            log.index("Built simulation snapshot sim")<log.index("$ xsim sim") and
            log.count("DUT ")==1 and log.count("\nRTL ")==3,"SPI elaboration or source trace")
    rows=[]
    if entry["id"]=="miso-release":
        loose=binary=strict=0
        for ns,pin,seen in [(121,'0','0'),(761,'1','1'),(1401,'z','z'),(1411,'z','0'),(1421,'z','1'),(1431,'z','z')]:
            neq="x" if pin=="z" else str(int(pin!=seen))
            two=str(int(seen=="1"))+str(int(pin=="1"))
            loose+=neq=="1"
            binary+=two[0]!=two[1]
            strict+=seen!=pin
            rows.append(f"OBS ns={ns} cs_n={int(pin=='z')} pin={pin} seen={seen} want={pin} bits={two} "
                        f"neq={neq} strict={int(seen!=pin)}")
        rows.append(f"RESULT loose={loose} binary={binary} strict={strict}")
        finish=1431
    else:
        overlap=wrong=binary=0
        for i,(bit,peer) in enumerate(zip("10110101","z0011zzz")):
            wire=bit if peer in ('z',bit) else 'x'
            captured=str(int(wire=="1"))
            overlap+=peer!="z"
            wrong+=wire!=bit
            binary+=captured!=bit
            rows.append(f"BIT ns={761+80*i} pos={7-i} pin={bit} peer={peer} bus={wire} bit={captured}")
        rows.append("HANDOFF ns=1411 pin=z peer=1 bus=1")
        rows.append(f"RESULT overlap={overlap} wrong={wrong} binary={binary}")
        finish=1411
    require(log.count("Vivado Simulator v2023.2")==1 and log.count("xsim v2023.2")==1 and
            log.count("Exiting xsim at")==1 and log.count("run -all\n")==1 and
            log.count("$finish called at time")==1 and
            "Time resolution is 1 ps\nrun -all\n"+"\n".join(rows)+f"\n$finish called at time : {finish} ns :" in log and
            re.findall(r"^(?:OBS|BIT|HANDOFF|RESULT)\b.*",log,re.M)==rows,"SPI measurements or termination")



FIR_QUESTIONS={"fir-floor":"fir4.sv","fir-rails":"fir4_pipeline.v"}


def fir_rtl(name,work=None):
    """Obtain a single unmodified arithmetic or pipeline file. No board wrappers."""
    ref=next(p/"labs/fir4" for p in ROOT.parents if (p/"labs/fir4/source.json").is_file())
    manifest=(ref/"source.json").read_bytes()
    require(hashlib.sha256(manifest).hexdigest()=="861774a0699af71f1dcad8a1e84b5964d640afb82d82e62ed3ede6d0e25b6f41",
            "FIR source manifest")
    meta=json.loads(manifest)
    base=FIR_QUESTIONS[name]
    key="rtl/"+base
    row,=[f for f in meta["files"] if f["path"]==key]
    data=(ref/"vendor/fir4"/key).read_bytes()
    digest=hashlib.sha256(data).hexdigest()
    require(len(data)==row["size"] and digest==row["sha256"],"FIR RTL changed "+base)
    if work is not None:
        (Path(work)/base).write_bytes(data)
    return f"DUT {meta['repo']} @ {meta['commit']}\nRTL {digest} {key}\n"


@lru_cache(maxsize=2)
def fir_expectations(name):
    """Replay externally, without HDL code or a simulator. Use Python integers."""
    lines=[]
    total=0
    if name=="fir-floor":
        # Distinct numerators, one window for each, not exhaustive four-word data.
        increments=((0,0,0,0),(1,0,0,0),(1,0,0,1),(0,1,0,0),
                    (1,1,0,0),(1,1,0,1),(0,1,1,0),(1,1,1,0))
        negative,positive=[0]*8,[0]*8
        wrong=0
        for ns,w in enumerate(range(-262144,262137),1):
            q,r=divmod(w,8)
            trunc=(abs(w)//8)*(-1 if w<0 else 1)
            total+=q
            (negative if w<0 else positive)[r]+=1
            wrong+=q!=trunc
            if w==-9:
                answer=f"w={w} shift={q} div={trunc}"
            if -9<=w<=9 or w in (-262144,262136):
                taps=tuple(q+i for i in increments[r])
                raw=sum(c*x for c,x in zip((4096,12288,12288,4096),taps))
                require(raw==4096*w and all(-32768<=x<32768 for x in taps),"Bad window")
                data=",".join(map(str,taps))
                lines.append(f"POINT ns={ns} w={w} taps={data} raw={raw} shift={q} div={trunc}")
        lines.extend(f"BIN r={i} neg={a} nonneg={b}" for i,(a,b) in enumerate(zip(negative,positive)))
        lines.append(f"SWEEP weights={ns} sum_y={total}")
        lines.append(f"RESULT {answer} misses={wrong}")
        return tuple(lines),ns
    history=[0,0,0]
    low=high=wrong=n=0
    for v in range(-32768,32768):
        for _ in range(4):
            w=v+3*history[0]+3*history[1]+history[2]
            history=[v,*history[:2]]
            total+=w//8
            n+=1
        require(w==8*v,"Incomplete window")
        gain=2*v
        late=int.from_bytes((gain&65535).to_bytes(2,"big"),"big",signed=True)
        sat=max(-32768,min(32767,gain))
        low+=gain< -32768
        high+=gain>32767
        wrong+=late!=sat
        if v==-16385:
            answer=f"y={v} wide={gain} late={late} sat={sat}"
        if -16386<=v<=-16383 or 16382<=v<=16385 or v in (-32768,-1,0,1,32767):
            k=n-1
            tick=15+10*k
            lines.append(f"STAGE ns={tick+1} k={k} x={v} a={2*v} b={2*v} sum={w}")
            lines.append(f"GAIN ns={tick+20} k={k} y={v} raw={w*4096} wide={gain} late={late} sat={sat}")
    lines.append(f"SWEEP sent={n} received={n} dc={n//4} low={low} high={high} sum_y={total}")
    lines.append(f"RESULT {answer} wrong={wrong}")
    return tuple(lines),15+10*(n+2)+1


def check_fir(entry,log):
    name=entry["id"]
    rows,finish=fir_expectations(name)
    require(log.split("\n",1)[1].startswith(fir_rtl(name)+"\n$ xvlog -sv exercise.sv\n"),"FIR origin")
    floor=name=="fir-floor"
    modules=["fir_math","fir4"] if floor else ["fir4_pipeline"]
    compiled=["fir_math_default","fir_math(OPT=1)"] if floor else ["fir4_pipeline"]
    require(re.findall(r"^\$ (.+)",log,re.M)==[" ".join(c) for c in COMMANDS] and
            re.findall(r"^INFO: \[VRFC 10-311\] analyzing module (\w+)$",log,re.M)==modules+["experiment"] and
            re.findall(r"^Compiling module work\.(.+)$",log,re.M)==compiled+["experiment"] and
            log.count("Built simulation snapshot sim")==1 and
            log.index("Built simulation snapshot sim")<log.index("$ xsim sim") and
            log.count("DUT ")==1 and log.count("\nRTL ")==1,"FIR elaboration")
    require(log.count("Vivado Simulator v2023.2")==1 and log.count("xsim v2023.2")==1 and
            log.count("Exiting xsim at")==1 and log.count("run -all\n")==1 and
            log.count("$finish called at time")==1 and log.index("$finish called at time")<log.index("Exiting xsim at") and
            "Time resolution is 1 ps\nrun -all\n"+"\n".join(rows)+f"\n$finish called at time : {finish} ns :" in log and
            tuple(re.findall(r"^(?:POINT|BIN|GAIN|STAGE|SWEEP|RESULT)\b.*",log,re.M))==rows,
            "FIR measurements or termination")


def check(entry, log):
    """Check real termination, the complete result line, and source identity."""
    digest = hashlib.sha256((ROOT / entry["file"]).read_bytes()).hexdigest()
    require(log.startswith(f"SHA256 {digest} {entry['file']}\n"), "Source differs from log")
    for command in COMMANDS:
        require("\n$ " + " ".join(command) + "\n" in log, "Missing " + command[0])
    require(not re.search(r"^(?:(?:CRITICAL )?WARNING|ERROR|FATAL):", log, re.I | re.M),
            "Simulator reported a warning or error")
    require("$finish called at time" in log, "No normal termination")
    observed = re.findall(r"^RESULT .*$", log, re.M)
    require(observed == [entry["result"]], f"Observed {observed}, expected {entry['result']}")
    if entry["id"] in FIR_QUESTIONS:
        check_fir(entry,log)
    if entry["id"] in MISO_QUESTIONS:
        check_miso(entry,log)
    if entry["id"] == "shift-cast":
        require(re.findall(r"^SAMPLE .+$",log,re.M)==['SAMPLE low=85 signed=-123 half=-62'],
                'Signed narrow slice or arithmetic shift')
    if entry["id"] == "serial-window":
        # Construct the entire wire bit string once. Independently slice the three windows.
        words=[0,0x85,0x52,0xff,0xc0,1]
        lines=[]
        misses=[0,0]
        for slot in (8,12):
            bits="0"+"".join(f"{w:08b}".ljust(slot,"0") for w in words)+"0"
            reg=0
            for n,sd in enumerate(bits):
                reg=((reg<<1)+int(sd))&255
                lines.append(f"PIN slot={slot} n={n} ws={int((n%(2*slot))>=slot)} sd={sd} shift={reg:02x}")
                if n>=9 and (n-9)%slot==0:
                    index=(n-9)//slot
                    w=words[index]
                    signed=w-256 if w>=128 else w
                    early,actual,late=(int(bits[a:a+8],2) for a in (n-9,n-8,n-7))
                    require(w==actual,"Word alignment")
                    misses[0]+=early!=w
                    misses[1]+=late!=w
                    lines.append(f"CHECK slot={slot} index={index} expected={w:02x} early={early:02x} "
                                 f"actual={actual:02x} late={late:02x} signed={signed}")
        require(misses==[10,10] and re.findall(r'^(?:PIN|CHECK) .+$',log,re.M)==lines,
                'Serial window or sign observation')
    if entry["id"] == "handle-input":
        require(re.findall('^(?:INPUT|REF) .+$', log, re.M)==[
            'INPUT local=17 caller=9 old=9', 'REF local=17 caller=9 old=9'],
            'Handle values before return differ from archived XSim 2023.2')
    if entry["id"] == "handle-inout":
        require(re.findall('^DURING .+$',log,re.M)==['DURING a=8 b=8'] and
                '$finish called at time : 2 ns' in log,'Caller sample or return time changed')
    if entry["id"] == "pulse-window":
        require(re.findall(r'^PIX .+$',log,re.M)==[f'PIX x={x} h={pair}' for x,pair in
                enumerate(('11','11','01','00','00','10','11','11'))], 'Active-low window')
    if entry["id"] == "pixel-enable":
        require(re.findall(r'^SAMPLE .+$',log,re.M)==[
            f'SAMPLE n={n} before={int(n%4==0)} after={int(n%4==3)} issued={n//4} x={int(n==8)}'
            for n in range(1,9)],'Pixel sampling phase')
    if entry["id"] == "time-label":
        # Compute the third edge and its successor independently from the half-period.
        a,b=(5+10*i for i in (2,3))
        trace=[f"EDGE n=3 raw={a} scaled={a*1000} tag=[{a*1000} ns]",
               f"SAME n=3 raw={a} tag=[{a:.2f} ns] twice=[{a:.2f} ns ns]",
               f"RESULT old=[{a*1000} ns] fixed=[{a:.2f} ns] now=[{b:.2f} ns] gap_ns={b-a}"]
        require(log.count("run -all\n")==1 and log.count("$finish called at time")==1 and
                "Time resolution is 1 ps\nrun -all\n"+"\n".join(trace)+
                f"\n$finish called at time : {b} ns :" in log and
                re.findall(r"^(?:EDGE|SAME|RESULT) .+$",log,re.M)==trace and
                "Vivado Simulator v2023.2" in log and "xsim v2023.2" in log and
                log.count("Exiting xsim at")==1,"Time label, scale or interval")
    if entry["id"] == "time-round":
        require(log.splitlines().count("SAMPLE rounded_ns=2 measured_ps=1600")==1 and
                "$finish called at time : 2 ns" in log, "Rounded tick or elapsed time")
    if entry["id"] == "bank-width":
        require(log.splitlines().count("RANGE left=-1 right=0")==1,"Single-bank packed range")
    if entry["id"] == "bank-stride":
        expected=[]
        for step in (4,5):
            for i in range(4):
                a=i*step
                row,bank=divmod(a,4)
                expected.append(f"BANK step={step} addr={a} lin={bank} xor_id={bank^row}")
        require(re.findall(r"^BANK .*$",log,re.M)==expected,"Unexpected bank mask inputs")
    if entry["id"] == "opposite-ends":
        require(re.findall(r"^(?:PUT|GET) .*$",log,re.M)==[
            "PUT id=1 heads=1,1", "PUT id=2 heads=1,2", "GET values=1,1",
            "PUT id=3 heads=2,3", "GET values=2,2", "GET values=3,3"], "Unexpected FIFO history")
    if entry["id"] == "due-cycle":
        rows = []
        for n in range(1,8):
            for lane, due, got, tag, value in {
                4:[(1,1,1,2,0),(2,1,1,0,16)], 5:[(1,1,1,0,0)],
                6:[(3,1,0,0,7)], 7:[(4,0,1,0,7)]
            }.get(n,[]):
                rows.append(f"DIFF lane={lane} n={n} due={due} got={got} tag={tag} sum={value}")
            a,c = (sum(x+delay<=n for x in (3,4,5)) for delay in (0,1))
            rows.append(f"EDGE n={n} accepted={a} compared={c} pending={a-c}")
        require(re.findall(r"^(?:EDGE|DIFF) .*$",log,re.M)==rows,"Unexpected due-cycle history")
    if entry["id"] == "frame-tail":
        bits = "0"+"101"+"10100110"+"0000"
        rows = [f"SHIFT sample={k} bit={bits[k-1]} window={int(bits[max(0,k-12):k],2):03x}"
                for k in range(1,17)]
        require(re.findall(r"^SHIFT .*$",log,re.M)==rows,"Incorrect frame sampling history")
    if entry["id"] == "hit-union":
        rows = ["RUN i=0 ok=1 seen=0f trusted=0f", "RUN i=1 ok=1 seen=3f trusted=3f",
                "RUN i=2 ok=0 seen=ff trusted=3f"]
        require(re.findall(r"^RUN .*$",log,re.M)==rows,"Incorrect coverage union")
    if entry["id"] == "coin-cap":
        cases = []
        for b in (65485,65486,65500,65535):
            cap = min(b+50,65535)
            cases.append(f"ADD old={b} full={b+50} wrapped={(b+50)%65536} credited={cap} gap={b+50-cap}")
        require(re.findall(r"^ADD .*$",log,re.M)==cases,"Unexpected balance history")
    if entry["id"] == "bcd-read":
        rows = [f"DIGIT pos={k} digit={65485//10**k%10} weight={10**k} sum={65485%10**(k+1)}"
                for k in range(5)]
        require(re.findall(r"^DIGIT .*$",log,re.M)==rows,"Unexpected BCD history")
    if entry["id"] == "mask-expand":
        records = re.findall(r"^MERGE .*$",log,re.M)
        expected = []
        for n in range(16):
            mask = sum(255 << (8*k) for k in range(4) if n & (1<<k))
            merged = (0x11223344 & ~mask) | (0xdeadbeef & mask)
            expected.append(f"MERGE be={n:04b} mask={mask:08x} result={merged:08x}")
        require(records==expected,"Incorrect byte enable history")
    if entry["id"] == "toggle-write":
        require(re.findall(r"^PRED .*$",log,re.M)==["PRED count=1 value=b5","PRED count=2 value=a6"],
                "Unexpected duplicate notification trace")
    if entry["id"] == "parity-fold":
        require(re.findall(r"^PAIR .*$",log,re.M)==["PAIR tx=96 rx=be parity=0 syndrome=0"],
                "Double-flip control did not match")
    if entry["id"] == "enable-delay":
        samples=re.findall(r"^SAMPLE .*$",log,re.M)
        require(samples==["SAMPLE en=1 en_d=0 line=0","SAMPLE en=0 en_d=1 line=0",
                          "SAMPLE en=1 en_d=0 line=0","SAMPLE en=0 en_d=1 line=1"],
                "Enable trace did not match")
    if entry["id"] == "typed-slot":
        require(re.findall(r"^[ABC] ok=.*$", log, re.M) ==
                ["A ok=1 n=37", "B ok=0 s=idle", "C ok=1 s=go n=37"], "Bad slot trace")
    if entry["id"] == "clock-step":
        require(re.findall(r"^EDGE .*$", log, re.M) == ["EDGE a=2 b=7"]
                and log.index("\nEDGE ") < log.index("\nRESULT "), "Wrong active-region sample")
    if entry["id"] in ("full-witness","env-filter","past-valid"):
        check_fifo_history(entry["id"],log)


def check_fifo_history(name,log):
    """Enumerate specification witnesses by the third '1', independent of the SV counters."""
    def third(bits):
        positions=[i for i,x in enumerate(bits,1) if x=="1"]
        return positions[2] if len(positions)>=3 else 0

    rows=[]
    actions=[]
    if name=="full-witness":
        elapsed=0
        for h in range(2,5):
            hits=pending=0
            for mask in range(1<<h):
                bits=f"{mask:0{h}b}"
                t=third(bits)
                if t:
                    hits+=1
                    pending+=int(t==h)
                    if t<h:
                        trigger=elapsed+10*t+5  # one reset edge, then t active edges
                        actions.extend((trigger+10,trigger,line) for line in (23,28))
                        rows.append(f"CAUGHT bits={bits} n={t+1} used=2 bad=3")
                    rows.append(f"WITNESS depth={h} bits={bits} first={t} pending={int(t==h)}")
                elapsed+=10*(1+h)
            rows.append(f"BOUND depth={h} paths={1<<h} seen={hits} pending={pending} checked={hits-pending}")
        result="RESULT seen=0,1,5 pending=0,1,3 good=2 caught=2"
        finish="1240 ns"
    elif name=="env-filter":
        groups=[[] for _ in range(4)]
        for mask in range(16):
            bits=f"{mask:04b}"
            allow=[True,"11" not in bits,bits[0]=="0",bits[-1]=="0"]
            flags="".join(str(int(a)) for a in reversed(allow))
            t=third(bits)
            rows.append(f"PATH bits={bits} allow={flags} first={t} failed={int(t==3)}")
            for group,legal in zip(groups,allow):
                if legal:
                    group.append(t)
        for k,group in enumerate(groups):
            rows.append(f"ENV k={k} kept={len(group)} seen={sum(bool(t) for t in group)} "
                        f"pending={group.count(4)} caught={group.count(3)}")
        result="RESULT seen=5,0,1,1 pending=3,0,1,0 caught=2,0,0,1"
        finish="0 fs"
    else:
        for n,(reset,write,used,valid) in enumerate([
                (0,0,0,0),(1,1,0,0),(1,1,1,1),(0,1,2,1),
                (1,1,0,0),(1,1,1,1),(1,1,2,1),(1,0,2,1)],1):
            rows.append(f"HIST n={n} rst_n={reset} wr={write} used={used} "
                        f"blocked={int(used==2 and write)} past_valid={valid}")
            if n==5:
                rows.append("RAW_FAIL n=5 used=0")
        actions=[(45,45,21),(75,75,21),(75,75,29)]
        result="RESULT raw_hit=1 raw_fail=1 guarded_hit=1 guarded_fail=0"
        finish="80 ns"
    actual=re.findall(r"^(?:BOUND|CAUGHT|WITNESS|ENV|PATH|HIST|RAW_FAIL|RESULT)\b.*$",log,re.M)
    require(actual==rows+[result],"Wrong FIFO witness trace")
    markers=re.findall(r"^Time: (\d+) ns Started: (\d+) ns Scope: /experiment File: [^\n]*exercise\.sv Line:(\d+)$",log,re.M)
    require(len(re.findall(r"^Time:",log,re.M))==len(actions)
            and sorted(tuple(map(int,m)) for m in markers)==sorted(actions),"Wrong SVA action or timing")
    require(len(re.findall(r"^SHA256 ",log,re.M))==1
            and log.count("$finish called at time")==1 and f"$finish called at time : {finish} :" in log
            and log.index(result)<log.index("$finish called at time") and log.count("run -all\n")==1
            and log.count("Exiting xsim at")==1 and "Vivado Simulator v2023.2" in log
            and "xsim v2023.2" in log,"Wrong prediction tool, run or stop")


def simulate(entry, record=False):
    name = entry["id"]
    source = ROOT / entry["file"]
    logfile = BUILD / f"{name}.log"
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix=f"{name}-") as work:
        target = Path(work) / "exercise.sv"
        shutil.copyfile(source, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        # Keep simultaneous invocations of the same exercise independent.
        transcript = Path(work) / "transcript.txt"
        with transcript.open("w", encoding="utf-8", newline="\n") as out:
            print(f"SHA256 {digest} {entry['file']}", file=out)
            if name in FIR_QUESTIONS:
                out.write(fir_rtl(name,work))
            if name in MISO_QUESTIONS:
                out.write(spi_rtl(work))
            for tool, *args in COMMANDS:
                executable = shutil.which(tool)
                if not executable:
                    raise RuntimeError(f"Missing {tool}. Add Vivado 2023.2 bin to PATH.")
                print("\n$ " + " ".join([tool, *args]), file=out, flush=True)
                result = subprocess.run([executable, *args], cwd=work, env=env, timeout=90,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT)
                output = result.stdout.decode("utf-8", errors="backslashreplace").replace("\r\n", "\n")
                print(output, file=out)
                if result.returncode:
                    out.flush()
                    shutil.copyfile(transcript, logfile)
                    raise RuntimeError(f"{tool} failed, see {logfile}")
        try:
            check(entry, transcript.read_text(encoding="utf-8"))
            if record:
                archive = Path(work) / "archive.log"
                shutil.copyfile(transcript, archive)
                archive.replace(ROOT / entry["log"])
        finally:
            transcript.replace(logfile)
    return logfile


def main():
    entries = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    require(len({e["id"] for e in entries}) == len(entries), "Duplicate ids")
    for entry in entries:
        name = entry["id"]
        require(re.fullmatch(r"[a-z]+(?:-[a-z]+)*", name), "Invalid id")
        require(entry["file"] == f"src/{name}.sv" and entry["log"] == f"logs/{name}.log",
                "Invalid exercise path")
        require(len(entry["options"]) == 3 and entry["answer"] in range(3), "Invalid quiz")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=["all", *[e["id"] for e in entries]])
    parser.add_argument("--audit", action="store_true", help="Read archived logs only")
    parser.add_argument("--record", action="store_true", help="Replace archived log after checks pass")
    args = parser.parse_args()
    if args.audit and args.record:
        parser.error("Choose either --audit or --record")
    selected = [e for e in entries if args.id in ("all", e["id"])]

    def run(entry):
        saved = ROOT / entry["log"]
        if args.audit:
            check(entry, saved.read_text(encoding="utf-8"))
        else:
            simulate(entry, args.record)
        return f"{entry['id']}  {entry['result']}"

    with ThreadPoolExecutor(max_workers=3) as pool:
        for message in pool.map(run, selected):
            print("PASS", message, flush=True)


if __name__ == "__main__":
    main()
