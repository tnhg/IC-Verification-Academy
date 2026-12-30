"""Independent symbol, phase, counter and generated-file checks for the Manchester lab."""
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
BASE=ROOT/"vendor/manchester"
META=json.loads((ROOT/"source.json").read_bytes())
MANIFEST="b8aec253eeb512ccacaa84ed122d0a9f8f415bf55b4a2deda69b43be4868a709"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
PY="python3 scripts/run_all.py"
MAKE="make all"
JS="node demo/check_model.js"
HASHES={PY:"cab23dd8979f84e040979fd42bfc7a631678392ebfabe1c6f56d3c97969d8344",
        MAKE:"5f975b3c12ffd8448c77944155e552e852abe5e795f71d20ca8994338aa55adb",
        JS:"62539d0224d65c588893b21c6d0cdd7ca26828acde71b99c8f979bf24415fc57"}
SUMMARY="PASS manchester | 5 upstream rates | 4096-bit check | 4 independent probes"
REASON="VALID_MISMATCH tick=5 expected=0 actual=1 illegal_pair=1"
DETECTED="DETECTED manchester | "+REASON
PROBES={
    "pairs":"PAIRS PASS rows=32 changed=16 illegal=16\npairs.sv:55: $finish called at 2086000 (1ps)\n",
    "stalls":"STALLS PASS masks=4096 clocks=61440 halves=26624 delivered=13312\nstalls.sv:43: $finish called at 655366000 (1ps)\n",
    "sweep":"SWEEP PASS rows=3241 words=129640 changed=3200 illegal=6320\nsweep.sv:62: $finish called at 2690036000 (1ps)\n"
}
STATS=[(0,0,0,0,0,0,199991),(100000,2,1,1,2,3,199991),(10000,43,15,28,43,45,199991),
       (1000,398,190,208,398,570,199991),(100,3985,2004,1981,3943,5896,199991)]


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def sources():
    check(sha256((ROOT/"source.json").read_bytes()).hexdigest()==MANIFEST,"Changed manifest")
    names={p.relative_to(BASE).as_posix() for p in BASE.rglob("*") if p.is_file()}
    check(names==set(META["files"]) and len(names)==20,"Missing or unknown original")
    for name,digest in META["files"].items():
        p=BASE/name
        check(BASE.resolve() in p.resolve().parents and not p.is_symlink(),"Bad path")
        b=p.read_bytes()
        check(sha256(b).hexdigest()==digest,"Original changed: "+name)
        yield name,b


def mutate(data):
    before=b".en     (en_d),"
    check(data.count(before)==1,"Unexpected link RTL")
    altered=data.replace(before,b".en     (en),")
    return altered,"Temporary RTL: decoder enable en_d -> en, sha256="+sha256(altered).hexdigest()


def compile_probe(name):
    return (f"iverilog -g2012 -Wall -s {name} -o {name}.vvp rtl/manchester_enc.v rtl/manchester_dec.v "
            f"rtl/prbs_gen.v rtl/prbs_check.v rtl/link_top.v {name}.sv")


def upstream(line,raw):
    check(sha256(raw.encode("utf-8")).hexdigest()==HASHES[line],"Unexpected output from "+line)
    check(not re.search(r"(?i)skip|fail|fatal|warning|mismatch",raw),"Upstream diagnostic")
    if line==JS:
        check(raw.count("\nPASS  ")==7 and "sim/prbs_rtl.txt (4096 bits)" in raw and
              raw.endswith("ALL MODEL CHECKS PASSED\n"),"Incomplete Node checks")
    else:
        check("ALL CHECKS PASSED\n" in raw and "GOLDEN MODEL: ALL CHECKS PASSED\n" in raw and
              "4096 bits identical.  PASS" in raw and raw.count("expected_viol=")==5,"Incomplete sweep")


def symbols():
    # Model the documented sequence as a list of previous bits.
    data=[0]*8+[1]
    for k in range(4096):
        data.append(data[-9]^data[-5])
    return data[9:]


def pair_rows():
    rows=[]
    for bit,gap,first,second in product(range(2),range(4),range(2),range(2)):
        tx=f"{bit}{1-bit}"
        rx=f"{bit^first}{(1-bit)^second}"
        rows.append(f"{bit} {gap} {first}{second} {tx} {rx} {rx[0]} {int(rx[0]==rx[1])} {gap+2}")
    return ("\n".join(rows)+"\n").encode()


def sweep_rows():
    # A flip in a first half changes one payload. Count its effect on
    # current, +5 and +9 comparisons. Overlaps cancel at the same comparison.
    rows=[]
    for count in range(3):
        for hits in combinations(range(80),count):
            first={h//2 for h in hits if h%2==0}
            last={h//2 for h in hits if h%2==1}
            mismatch=first ^ {i+5 for i in first} ^ {i+9 for i in first}
            errors=sum(9<=i<40 for i in mismatch)
            a,b=([-1]*(2-count))+list(hits)
            rows.append(f"{a} {b} {len(first)} {len(first^last)} {errors} 31")
    check(len(rows)==3241,"Wrong sweep population")
    return ("\n".join(rows)+"\n").encode()


def reports():
    csv=["inv_rate,injected,first_half,second_half,violations,prbs_errors,checked_bits"]
    csv.extend(",".join(map(str,r)) for r in STATS)
    bits="".join(map(str,symbols())).encode()
    return {"prbs_rtl.txt":bits,"link_results.csv":("\n".join(csv)+"\n").encode(),
            "pairs.txt":pair_rows(),"sweep.txt":sweep_rows()}


def receipt(name,data,want):
    check(data==want,"Mismatch: "+name)
    return f"VERIFIED {name} bytes={len(data)} sha256={sha256(data).hexdigest()}"


def trace(fault):
    result=[]
    # Construct an ordered sequence of half-bits independently from the line model.
    line=[v for bit in symbols()[:12] for v in (bit,1-bit)]
    inbox=[]
    sent=delayed=wire=valid=bit=viol=accepted=illegal=0
    for tick in range(6 if fault else 30):
        en=int(tick==2 or 5<=tick<=27)
        dec=en if fault else delayed
        result.append(f"TRACE tick={tick} rst_n={int(tick>0)} en={en} delayed={delayed} dec={dec} wire={wire} slot={len(inbox)}")
        accepted+=valid
        illegal+=viol
        if dec:
            inbox.append(wire)
        valid=int(len(inbox)==2)
        viol=0
        if valid:
            bit=inbox[0]
            viol=int(inbox[0]==inbox[1])
            inbox.clear()
        if en:
            wire=line[sent]
            sent+=1
        delayed=en
        result.append(f"AFTER tick={tick} tx={wire} next_slot={len(inbox)} valid={valid} bit={bit} viol={viol} "
                      f"sent={(sent+1)//2} locked={int(accepted>=9)} checked={max(0,accepted-9)} errors=0 illegal={illegal}")
    if fault:
        result.extend(["FATAL: timeline.sv:25: "+REASON,"       Time: 66000  Scope: timeline"])
    else:
        result.extend(["TIMELINE PASS ticks=30 sent=12 received=12 checked=3",
                       "timeline.sv:36: $finish called at 306000 (1ps)"])
    return "\n".join(result)+"\n"

def validate(text,fault=False,files=None):
    header,stamp,body=text.split("\n",2)
    check(header==f"{META['repo']} @ {META['commit']}","Wrong revision")
    check(datetime.fromisoformat(stamp).utcoffset()==timedelta(0),"Not UTC")

    def consume(expected):
        nonlocal body
        check(body.startswith(expected),"Expected "+expected.strip().splitlines()[0][:72])
        body=body[len(expected):]

    def command(line,output="",rc=0):
        consume(f"\n$ {line}\n{output}EXIT {rc}\n")

    consume(IV+"\n"+VVP+"\n")
    if fault:
        _,message=mutate((BASE/"rtl/link_top.v").read_bytes())
        consume(message+"\n")
    else:
        want=reports()
        check(set(files)==set(want),"Wrong result files")
        version=body.split("\n",3)[2]
        check(re.fullmatch(r"v(\d{2})\.\d+\.\d+",version) and int(version[1:3])>=18,"Bad Node version")
        command("node --version",version+"\n")
        for script in (PY,MAKE):
            consume("\n$ "+script+"\n")
            out,body=body.split("EXIT 0\n",1)
            upstream(script,out)
            for name in ("prbs_rtl.txt","link_results.csv"):
                consume(receipt(name,files[name],want[name])+"\n")
            consume("MATCH docs/link_results.md "+META["files"]["docs/link_results.md"]+"\n")
            consume("\n$ "+JS+"\n")
            out,body=body.split("EXIT 0\n",1)
            upstream(JS,out)
        for name,result in PROBES.items():
            command(compile_probe(name))
            command(f"vvp -N {name}.vvp",result)
            key=name+".txt"
            if key in want:
                consume(receipt(key,files[key],want[key])+"\n")
    command(compile_probe("timeline"))
    command("vvp -N timeline.vvp",trace(fault),int(fault))
    consume((DETECTED if fault else SUMMARY)+"\n")
    check(not body,"Unexpected tail")
