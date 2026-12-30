"""Deterministic receipts for the upstream CI and the lab's four independent checks."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
BASE=ROOT/"vendor/uartvote"
META=json.loads((ROOT/"source.json").read_bytes())
MANIFEST="c76872aa382b9457542b58f28d5adab2c93ce66e933f690c9cf6aeda32a709c9"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
VERILATOR="Verilator 5.020 2024-01-01 rev (Debian 5.020-1)"
SPECS=[("8N1",270,285),("8E1",286,301),("7O2",286,301),("9E1-8x",286,301),("8N1-9600",110,125)]
TEST="".join(f"  {n:<10} PASS  (words checked: {w} checks: {c} errors: 0)\n" for n,w,c in SPECS)
LINT="".join("verilator --lint-only -Wall --top-module uart_rx "+g+"rtl/baud_gen.v rtl/uart_rx.v\n"
             for g in ("","-GPARITY=2 -GSTOP_BITS=2 -GDATA_BITS=9 ","-GOVERSAMPLE=8 -GDATA_BITS=5 "))+"lint clean\n"
WAVE=[
    ("iverilog -g2005 -o build/tb_wave.vvp tb/tb_wave.v rtl/baud_gen.v rtl/uart_rx.v",""),
    ("vvp -n build/tb_wave.vvp","VCD info: dumpfile build/tb_wave.vcd opened for output.\n"
                               "tb/tb_wave.v:66: $finish called at 444435948 (1ps)\n"),
    ("python3 scripts/wave_svg.py build/tb_wave.vcd docs/img","wrote docs/img/wave_frame.svg and docs/img/wave_errors.svg\n")]
SUMMARY="PASS uartvote | 5 upstream configurations | 4 independent probes | 3 lint runs | 2 SVGs matched"
REASON="WORD_MISMATCH cycle=680 expected=96 got=9e parity_err=1 noise=1"
DETECTED="DETECTED uartvote | "+REASON
FORMATS=("FORMATS PASS frames=1024 observations=2048 parity_flags=1024 frame_flags=1024 break_flags=2\n"
         "formats.sv:48: $finish called at 7004166000 (1ps)\n")


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def sources():
    check(sha256((ROOT/"source.json").read_bytes()).hexdigest()==MANIFEST,"Source metadata changed")
    names={p.relative_to(BASE).as_posix() for p in BASE.rglob("*") if p.is_file()}
    check(names==set(META["files"]) and len(names)==19,"Missing or unknown original")
    for name,digest in META["files"].items():
        p=BASE/name
        check(BASE.resolve() in p.resolve().parents and not p.is_symlink(),"Bad path")
        b=p.read_bytes()
        check(sha256(b).hexdigest()==digest,"Source changed: "+name)
        yield name,b


def mutate(data):
    old=b"wire vote       = (s0 & s1) | (s0 & rx_sync) | (s1 & rx_sync);"
    check(data.count(old)==1,"Unexpected RTL")
    bad=data.replace(old,b"wire vote       = s1;")
    return bad,"Temporary RTL: majority -> middle sample only, sha256="+sha256(bad).hexdigest()


def compile_probe(name,osample=None):
    opt=f"-Psamples.OS={osample} " if osample else ""
    return f"iverilog -g2012 -Wall -s {name} -o {name}.vvp {opt}rtl/baud_gen.v rtl/uart_rx.v {name}.sv"


def simulate_probe(name):
    return f"vvp -N {name}.vvp"


def verify_svg(rel,data):
    check(sha256(data).hexdigest()==META["files"][rel],"Waveform changed")
    return f"SVG SAME {rel} sha256={META['files'][rel]}"


def host_result():
    # The old word is consumed before taking a simultaneous replacement.
    rows=[]
    for mode,read_at in enumerate([1383,1384,1385,None]):
        valid,data,overrun,parity=1,"5a",0,0
        for cycle in range(1383,1388):
            rd=int(cycle in (read_at,1387))
            if rd:
                valid=overrun=0
            if cycle==1384:
                if valid:
                    overrun=1
                else:
                    valid,data,parity=1,"a4",1
            rows.append(f"HOST mode={mode} cycle={cycle} rd={rd} valid={valid} data={data} overrun={overrun} parity={parity}")
    return "\n".join(rows)+"\nHOST PASS scenarios=4 frames=8\nhost.sv:43: $finish called at 55566000 (1ps)\n"


def matrix_result(osample):
    rows=[]
    for tx in (0x96,0x4f):
        # Transmitted sequence is D0..D7, the even parity bit, then stop.
        bits=f"{tx:08b}"[::-1]
        symbols=bits+str(bits.count("1")%2)+"1"
        for n in range(10):
            for mask in range(8):
                triplet=f"{mask:03b}"
                vote=sorted(triplet)[1]
                observed=symbols[:n]+vote+symbols[n+1:]
                data=int(observed[:8][::-1],2)
                noise=int(len(set(triplet))>1)
                parity=observed[:9].count("1")%2
                frame=int(observed[9]=="0")
                rows.append(f"{osample} {tx:02x} {n+1} {triplet} {data:02x} {noise} {parity} {frame}")
    time={8:1104006000,16:1091206000}[osample]
    return (f"SAMPLES PASS os={osample} rows=160 noisy=120 changed_data=64\n"
            f"samples.sv:60: $finish called at {time} (1ps)\n",("\n".join(rows)+"\n").encode())


def trace_result(fault):
    rows=[]
    received=""
    noise=0
    for tick,bit in enumerate("0"+f"{0x96:08b}"[::-1]+"01"):
        triple=""
        for position in range(3):
            cycle=tick*64+32+position*4
            if cycle==292:
                rows.append("PULSE cycle=290 tick=4 wire=1 synced=0")
            sync="1" if cycle==292 else bit
            triple+=sync
            rows.append(f"SAMPLE tick={tick} cycle={cycle} os={7+position} wire={bit} synced={sync}")
        vote=triple[1] if fault else sorted(triple)[1]
        noisy=int(len(set(triple))>1)
        noise|=noisy
        rows.append(f"DECIDE tick={tick} cycle={cycle} samples={triple} vote={vote} noisy={noisy}")
        if 1<=tick<=8:
            received=vote+received
        shift=int(received.ljust(8,"0"),2)
        valid=int(tick==10)
        data=shift if valid else 0
        perr=valid*(received.count("1")%2)
        rows.append(f"AFTER tick={tick} cycle={cycle} shift={shift:02x} acc={noise} par=0 valid={valid} "
                    f"data={data:02x} noise={valid*noise} error={perr} frame=0 brk=0 overrun=0")
    if fault:
        rows.extend(["FATAL: timeline.sv:49: "+REASON,"       Time: 6836000  Scope: timeline"])
    else:
        rows.extend(["READ cycle=684 rd=1 valid=0 busy=0",
                     "TIMELINE PASS samples=33 symbols=11 data=96",
                     "timeline.sv:55: $finish called at 6876000 (1ps)"])
    return "\n".join(rows)+"\n"


HASHES={
    "7O2": "8023bd7334465d5709721bcb4440a5cb6edca4ca009258d98fd5bd08b10fc7de",
    "8E1": "240306402fb065674cd6cc09c77823c9b1ce5c49659d73c4dab52b10b986c636",
    "8N1-9600": "052b441ef46f1e94fe0540b605649d51a55f4ccb68920e50272814ae208fdf27",
    "8N1": "63edff57bacba1b7b35d2b5796300c46eb383ddbbba7ed7aa4ceb7bcac4f2cb5",
    "9E1-8x": "1674dbc3d5ee1a367299e308b36ca82c3d27601f46daea7f588e2e28bf13263e"
}

def verify_subtest(text,spec):
    name,words,checks=spec
    check(sha256(text.encode()).hexdigest()==HASHES[name],"Unexpected raw "+name+" transcript")
    check(re.findall(r"(?m)^\[T(\d+)\]",text)==[str(t) for t in range(1,11)],"Missing subtest")
    check("RESULT: PASS" in text and "FAIL" not in text and "WARNING" not in text,"Failed "+name)
    check(("skipped (PARITY=0)" in text)==("N" in name),"Wrong parity test")
    check(f"words checked: {words} checks: {checks} errors: 0" in " ".join(text.split()),"Bad totals")


def validate(text,fault=False,matrix=None):
    """Read every command in order and reject extra text, missing checks or synthetic samples."""
    header,stamp,body=text.split("\n",2)
    check(header==f"{META['repo']} @ {META['commit']}","Wrong revision")
    check(datetime.fromisoformat(stamp).utcoffset()==timedelta(0),"Wrong timestamp")

    def take(expected):
        nonlocal body
        check(body.startswith(expected),"Expected "+expected.strip().splitlines()[0][:92])
        body=body[len(expected):]

    def command(line,output="",rc=0):
        take(f"\n$ {line}\n{output}EXIT {rc}\n")

    if not fault:
        packages=json.loads((ROOT.parent/"nmea/packages.json").read_bytes())
        check(len(packages)==6,"Missing package")
        for name,spec in packages.items():
            take(f"DEB {name} {spec['sha256']}\n")
    take(IV+"\n"+VVP+"\n")
    if fault:
        _,receipt=mutate((BASE/"rtl/uart_rx.v").read_bytes())
        take(receipt+"\n")
    else:
        command("verilator --version",VERILATOR+"\n")
        command("make lint",LINT)
        command("make test",TEST)
        for spec in SPECS:
            name=spec[0]
            take(f"BEGIN {name}\n")
            raw,body=body.split(f"END {name} exit=0\n",1)
            verify_subtest(raw,spec)
        for line,result in WAVE:
            command(line,result)
        for which in ("frame","errors"):
            rel=f"docs/img/wave_{which}.svg"
            take(verify_svg(rel,(BASE/rel).read_bytes())+"\n")
        for name,expected in [("formats",FORMATS),("host",host_result())]:
            command(compile_probe(name))
            command(simulate_probe(name),expected)
        expected=b""
        for osample in (8,16):
            result,rows=matrix_result(osample)
            command(compile_probe("samples",osample))
            command(simulate_probe("samples"),result)
            expected+=rows
        check(expected==matrix and len(set(matrix.splitlines()))==320,"Missing or wrong sample matrix")
    command(compile_probe("timeline"))
    command(simulate_probe("timeline"),trace_result(fault),int(fault))
    take((DETECTED if fault else SUMMARY)+"\n")
    check(not body,"Unexpected log tail")
