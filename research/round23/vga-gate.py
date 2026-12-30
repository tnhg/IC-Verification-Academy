"""Exercise the VGA archive validators independently of evidence.json checksums."""
from pathlib import Path
import sys, tempfile, shutil
from zipfile import ZipFile, ZIP_DEFLATED
import json
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent
lab=next(p for p in (base/"vga",base.parents[1]/"labs/vga") if (p/"checks.py").exists())
sys.path.insert(0,str(lab))
from contract import VERDICTS, sources, evidence
from checks import validate
from pixels import inspect
logs=lab/"logs"
sources()
count=0

def reject(name,call,reason):
    global count
    try:
        call()
    except ValueError as exc:
        assert reason in str(exc),str(exc)
        print("REJECT",name,"|",str(exc).split(":")[0])
        count+=1
    else:
        raise AssertionError(name)

def body(mode):
    data=(logs/(mode+".log")).read_text("utf8")
    verdict=VERDICTS[mode]+"\n"
    assert data.endswith(verdict)
    return data[:-len(verdict)]

for key in VERDICTS:
    assert validate(logs,body(key),key)==VERDICTS[key]
print("BASELINE all three transcripts + both PPM archives + both row tables verified")
for key,before,after,name in [
    ("vga","-g2005","-g2012","wrong-language"),
    ("vga","2457601","2457600","visible-count-minus-one"),
    ("vga","930400","930399","blank-minus-one"),
    ("vga","ns=3280","ns=3281","wrong-sample-time"),
    ("vga","rgb=fc expected=fc","rgb=ff expected=fc","wrong-colour"),
    ("vga","active=0 hs=1","active=1 hs=1","false-active"),
    ("vga","stability=3780000","stability=3779999","missing-stability-check"),
    ("vga.fault","991863","991862","wrong-error-count"),
    ("vga.fault","pixel 147","pixel 148","first-failure-shift"),
    ("vga.fault","actual=ff","actual=fc","false-fatal"),
    ("vga.fault","EXIT 1","EXIT 0","swallowed-exit"),
    ("vga.fault","EXIT 1","EXIT 1\nTRACE tick=5","unearned-continuation"),
    ("language","FIRST_PIXEL actual=xx","FIRST_PIXEL actual=ff","misstated-2012-first"),
    ("language","rgb=ff","rgb=xx","misstated-2005-first")
]:
    raw=body(key)
    assert before in raw
    changed=raw.replace(before,after,1)
    reject(name,lambda:validate(logs,changed,key),"Extra or missing" if name=="unearned-continuation" else "Line ")
with tempfile.TemporaryDirectory(dir=base) as temp:
    out=Path(temp)
    archive=out/"vga.frames.zip"
    with ZipFile(logs/archive.name) as z:
        frames={p:z.read(p) for p in z.namelist()}
    target="pattern_0.ppm"
    first=frames[target]
    for name,replace,reason in [
        ("missing-frame",None,"Image manifest"),
        ("wrong-header",first.replace(b"P3",b"P6",1),"P3 header"),
        ("wrong-coordinate",first.replace(b"255 255 255\n",b"0 0 0\n",1),"Unexpected pixel"),
        ("missing-last-pixel",first.rsplit(b"\n",2)[0]+b"\n","pixel count")
    ]:
        with ZipFile(archive,"w",compression=ZIP_DEFLATED,compresslevel=1) as z:
            for p,data in frames.items():
                if p!=target or replace is not None:
                    z.writestr(p,replace if p==target else data)
        reject(name,lambda:inspect(archive,False),reason)
    reject("normal-read-as-fault",lambda:inspect(logs/archive.name,True),"Unexpected pixel")
    reject("fault-read-as-normal",lambda:inspect(logs/"vga.fault.frames.zip",False),"Unexpected pixel")
    shutil.copyfile(logs/archive.name,archive)
    key="vga.frames.json"
    rows=json.loads((logs/key).read_text("utf8"))
    rows["rows"][0]="00"+rows["rows"][0][2:]
    changed=(json.dumps(rows,separators=(",",":"))+"\n").encode()
    assert len(changed)==(logs/key).stat().st_size and changed!=(logs/key).read_bytes()
    (out/key).write_bytes(changed)
    reject("wrong-raster-row",lambda:evidence("vga",out),"Measured display rows changed")
assert count==21
print("PASS vga gate",count,"deliberate defects rejected below manifest layer")
