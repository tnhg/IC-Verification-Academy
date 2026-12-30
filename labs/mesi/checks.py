"""Semantic gates shared by fresh simulation and offline review."""
from hashlib import sha256
import json
from pathlib import Path
import re

import formal
from oracle import check, explore, protocol, encoded, activation, LETTERS
from runtime import ROOT, VERSIONS, PACKAGES

SOURCE=ROOT/"vendor/mesi"
META=json.loads((ROOT/"source.json").read_bytes())
COMPILE="iverilog -g2012 -s probe -o probe.vvp rtl/mesi_line.v rtl/mesi_cache_core.v rtl/mesi_multi_cache.v probe.sv"
SUCCESS="PASS mesi | upstream=4/4 | k-induction=2 | original cover=3+19 | antecedents=36 | transitions=36+141"
DETECTED="DETECTED mesi | P2 P8 step=4 | first violation step=3 | NEXT_STATE tick=2 expected=ISS actual=IMS"


def sha(raw):
    return sha256(raw).hexdigest()


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="c1ea57b28f8c2ac0e3f3316ce917b567c706865f091a2ee6a449f5ddbac8e30a","Source manifest")
    files={f.relative_to(SOURCE).as_posix():f.read_bytes() for f in SOURCE.rglob("*") if f.is_file()}
    check(len(files)==11 and {name:sha(data) for name,data in files.items()}==META["files"],"Source files changed")
    check(b"MIT License" in files["LICENSE"] and b"2026 Nimisha Deepak" in files["LICENSE"],"License")
    check((ROOT/"activation.svh").read_bytes()==activation().encode(),"Extra antecedent guards")
    return files


def vectors(fault):
    if not fault:
        for peers in (False,True):
            text,cells,triggers=explore(peers)
            check((len(cells),sum(cells.values()),len(triggers))==((11,141,36) if peers else (4,36,0)),
                  "State and input budget")
            yield "PEERS" if peers else "LINE",text," +peers" if peers else ""
    rows="".join(f"{2*rst} {r} {w} 0 {encoded(pre)} {encoded(post)} {br} {bw}\n"
                 for t,rst,r,w,pre,br,bw,post in protocol())
    yield "DEMO",rows," +peers +trace"


def vector_step(name,data,flags):
    return [f"VECTORS {name} sha256="+sha(data.encode("ascii")),
            f"$ vvp probe.vvp +rows={len(data.splitlines())}"+flags]


def summary(folder,fault,details,sample):
    mark="formal.fault" if fault else "formal"
    for suffix in ("log","zip"):
        name=f"{mark}.{suffix}"
        yield f"EVIDENCE {name} sha256="+sha((folder/name).read_bytes())
    yield from details
    wave="counterexample.vcd" if fault else "ownership.vcd"
    check((folder/wave).read_bytes()==sample.encode("utf8"),"Bad exported trace")
    yield f"WAVE {wave} sha256="+sha(sample.encode("utf8"))
    for row in formal.vcd(sample,True,fault):
        yield (f"SMT step={row.step} rst_n={row.rst} rd={row.rd:03b} wr={row.wr:03b} state={row.state} "
               f"BusRd={row.bus_r:03b} BusRdX={row.bus_w:03b}")


def expected_run(fault):
    yield "$ "+COMPILE
    yield "EXIT 0"
    for name,txt,flags in vectors(fault):
        yield from vector_step(name,txt,flags)
        if name=="DEMO":
            for t,rst,r,w,old,br,bw,new in protocol():
                yield f"TRACE tick={t} rst_n={rst} rd={r:03b} wr={w:03b} state={old} BusRd={br:03b} BusRdX={bw:03b}"
                if fault and t==2:
                    yield "AFTER tick=2 state=IMS expected=ISS"
                    yield "FATAL: probe.sv:55: NEXT_STATE tick=2 expected=ISS actual=IMS"
                    yield "       Time: 25000  Scope: probe"
                    yield "EXIT 1"
                    return
                yield f"AFTER tick={t} state={new} expected={new}"
        elif name=="PEERS":
            def decode(bits):
                return "".join(LETTERS[int(bits[i:i+2],2)] for i in range(0,6,2))
            for line in txt.splitlines():
                kind,r,w,_,pre,post,br,bw=line.split()
                if kind=="2":
                    yield (f"EDGE state={decode(pre)} rd={int(r):03b} wr={int(w):03b} "
                           f"BusRd={int(br):03b} BusRdX={int(bw):03b} next={decode(post)}")
        rows=len(txt.splitlines())
        hits=sum(line.startswith("2 ") for line in txt.splitlines())
        yield f"PROBE PASS peers={int(name!='LINE')} trace={int(name=='DEMO')} rows={rows} checks={hits}"
        yield f"probe.sv:65: $finish called at {rows*10000} (1ps)"
        yield "EXIT 0"


def validate(folder,raw,fault):
    head,body=raw.split("BEGIN CHECKS\n")
    rows=head.splitlines()
    check(rows[0]==META["repo"]+" @ "+META["commit"] and all(v in rows for v in VERSIONS.values()),
          "Simulator identity")
    for name,(_,digest,_) in PACKAGES.items():
        check("VERIFIED "+name+" "+digest in rows,"Package digest")
    check(("MUTATION " in head)==fault and (not fault or formal.MUTANT in head),"Mutation flag")
    details,sample=formal.inspect(folder,fault,sources())
    want=list(summary(folder,fault,details,sample))+list(expected_run(fault))
    got=body.splitlines()
    for line,(a,b) in enumerate(zip(want,got),1):
        check(a==b,f"Record {line} wanted {a} read {b}")
    check(len(got)==len(want),"Missing or excess records")
    return DETECTED if fault else SUCCESS
