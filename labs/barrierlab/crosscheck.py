"""Recheck the linked RTL, UVM source ranges and CDC sample offset."""
from pathlib import Path
import hashlib
import json

repo = Path(__file__).resolve().parents[2]
source = repo/"content/uvm"
manifest = json.loads((source/"manifest.json").read_bytes())
lab = repo/"labs/barrierlab"
cdc = repo/"labs/cdcbus"
for lesson in json.loads((repo/"content/uvm/barrier.json").read_bytes()):
    path = lesson["file"][5:]
    raw = (source/lesson["file"]).read_bytes()
    assert len(raw.splitlines()) >= lesson["end"]
    assert hashlib.sha1(f"blob {len(raw)}\x00".encode()+raw).hexdigest() == manifest["blobs"][path]
    assert lesson["url"] == f'https://github.com/accellera-official/uvm-core/blob/{manifest["sha"]}/{path}#L{lesson["line"]}-L{lesson["end"]}'
    print("PASS",lesson["id"],lesson["line"],lesson["end"],manifest["blobs"][path])
for vend in (lab/"vendor").iterdir():
    dst=cdc/"vendor/cdcbus"/("rtl" if vend.suffix==".sv" else "")/vend.name
    assert vend.read_bytes()==dst.read_bytes()
    print("PASS",vend.name,hashlib.sha256(vend.read_bytes()).hexdigest())
def fields(record):
    return dict(s.split("=",1) for s in record.split()[1:])
lines = (cdc/"logs/cdcbus.log").read_text(encoding="utf8").splitlines()
project = {int(fields(s)["tick"]):(i,fields(s)) for i,s in enumerate(lines,1) if s.startswith("AFTER tick=")}
tracks = []
for stem in ("bar-reuse","bar-reuse-fault"):
    lines = (lab/f"logs/{stem}.log").read_text(encoding="utf8").splitlines()
    tracks.append({(s.split()[0],int(fields(s)["round"])):fields(s) for s in lines if s.startswith(("BAR_SRC ","BAR_DST ","BAR_IDLE "))})
assert len(tracks[0])==len(tracks[1])==6
for marker,nominal in tracks[0].items():
    fault=tracks[1][marker]
    if marker==("BAR_DST",2):
        assert nominal["waiters"]=="1" and fault["waiters"]=="0"
        assert {**nominal,"waiters":"0"}==fault
    else:
        assert nominal==fault
for turn,word,ticks in ((1,"a1",(0,7,22)),(2,"b2",(24,31,46))):
    for tick,key in zip(ticks,("BAR_SRC","BAR_DST","BAR_IDLE")):
        num,p=project[tick]
        b=tracks[0][key,turn]
        assert int(p["ns"])+1==int(b["ns"])
        assert p["busy"]==b["busy"]
        if key=="BAR_SRC":
            assert p["edge"]=="S" and p["send"]=="1" and p["req"]=="1" and p["hold"]==word==b["data"]
        elif key=="BAR_DST":
            assert p["edge"]=="D" and p["recv"]=="1" and p["ack"]=="1" and p["dout"]==word==b["data"]
        else:
            assert p["edge"]=="S" and p["ack"]==p["busy"]==p["req"]==p["recv"]=="0"
        print(f'PASS cdcbus.log L{num} tick={tick} {p["ns"]} ns -> {key} {b["ns"]} ns round={turn}')
fault = (cdc/"logs/cdcbus.fault.log").read_text(encoding="utf8")
assert "FLAG EARLY_IDLE tick=11 ns=57 expected=1 busy=0" in fault
assert "DELIVERY tick=18 ns=84 word=b2 expected=1 recv=0 accepted=2 delivered=1" in fault
print("PASS hardware control - busy prematurely drops at 57 ns, delivery check fails at 84 ns")
