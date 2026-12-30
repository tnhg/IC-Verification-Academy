"""Parse measured P3 pixels, check the geometry independently and pack lossless display data."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

NAMES=[f"pattern_{k}.ppm" for k in range(8)]
HEADER=b"P3\n640 480\n255\n"
BARS=bytes.fromhex("ff fc 1f 1c e3 e0 03 00")
PALETTE={f"{(p>>5)*255//7} {((p>>2)&7)*255//7} {(p&3)*85}".encode():p for p in range(256)}


def sha(raw):
    return sha256(raw).hexdigest()


def check(ok,why):
    if not ok:
        raise ValueError(why)


def pack(directory,archive):
    check(sorted(f.name for f in directory.glob("*.ppm"))==NAMES,"Missing or unexpected images")
    with ZipFile(archive,"w") as out:
        for name in NAMES:
            out.writestr(ZipInfo(name),(directory/name).read_bytes(),compress_type=ZIP_DEFLATED,compresslevel=6)


@lru_cache(maxsize=3840)
def model(k,y):
    """Independent row model in the visible coordinate system."""
    if k==0:
        return b"".join(bytes([p])*80 for p in BARS)
    if k==1:
        return b"".join(bytes([(i*32,i*4,i//2)[y//160]])*80 for i in range(8))
    if k==2:
        return bytes([255])*640 if y%32==0 or y==479 else (b"\xff"+bytes(31))*19+b"\xff"+bytes(30)+b"\xff"
    if k==3:
        half=(bytes(32),bytes([255])*32)
        return (half[(y//32)%2]+half[1-(y//32)%2])*10
    if k==4:
        if y in (0,239,240,479):
            return bytes([255])*640
        return (b"\xff"+bytes(318)+b"\xff")*2
    if k in (5,6):
        return bytes([255 if k==5 else 0])*640
    if k==7:
        return b"\xe0"*213+b"\x1c"*213+b"\x03"*214
    raise ValueError("Unknown pattern")


def inspect(archive,fault):
    """Keep raw PPM bytes authoritative. JSON shares repeated rows without interpolation."""
    rows={}
    frames=[]
    total=0
    with ZipFile(archive) as z:
        check(z.namelist()==NAMES and all(1800000<=v.file_size<=3700000 for v in z.infolist()),"Image manifest")
        for k,name in enumerate(NAMES):
            data=z.read(name)
            check(data.startswith(HEADER) and data.endswith(b"\n"),"P3 header or newline")
            fields=data[len(HEADER):-1].split(b"\n")
            check(len(fields)==640*480,name+" pixel count")
            image=[]
            differences=0
            first=None
            for y in range(480):
                raw=fields[640*y:640*(y+1)]
                actual=bytes(map(PALETTE.__getitem__,raw))
                wanted=model(k,y)
                # Upstream switches at the next enable after x=0 has reached the pins.
                # Sync stages and output register defer the ungated change until x=3.
                if fault and y>=240:
                    other=model((k+1)%8,y)
                    predicted=wanted[:3]+other[3:] if y==240 else other
                else:
                    predicted=wanted
                check(actual==predicted,f"Unexpected pixel in {name} row {y}")
                if actual!=wanted:
                    for x,(p,q) in enumerate(zip(actual,wanted)):
                        if p!=q:
                            differences+=1
                            if first is None:
                                first=[x,y,p,q]
                image.append(rows.setdefault(actual,len(rows)))
            frames.append(dict(pattern=k,sha256=sha(data),first=first,differences=differences,rows=image))
            total+=differences
    check(total==(991863 if fault else 0),"Wrong mismatch count")
    check(not fault or frames[0]["first"]==[3,240,0,255],"Wrong first mismatch")
    report=dict(width=640,height=480,mode="fault" if fault else "normal",differences=total,
                frames=frames,rows=[row.hex() for row in rows])
    # Preserve exact recorded rows. Work from real PPM files even for faulty images.
    payload=(json.dumps(report,separators=(",",":"))+"\n").encode()
    return payload,frames
