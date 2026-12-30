"""Independent memory model. Number physical bits from zero, logical check columns from one."""
from hashlib import sha256
from itertools import combinations

WORDS=(0x00000000,0xffffffff,0x55555555,0xa5a51234,0xaaaaaaaa,0x075d9c5a,0x0b5b92d9,0x0f599158,
       0x334797d7,0x37459656,0x3b4394d5,0x3f418b54,0x234f89d3,0x274d8852,0x2b4b8ed1,0x2f498d50)
COLUMNS=(3,5,6,7,9,10,11,12,13,14,15,17,18,19,20,21,22,23,24,25,26,27,28,29,
         30,31,33,34,35,36,37,38,1,2,4,8,16,32,0)


def check(ok,why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return sha256(raw).hexdigest()


def syndrome(raw):
    value=0
    for bit,column in enumerate(COLUMNS):
        if raw>>bit&1:
            value ^= column
    return value


def encoded(word):
    lower=word|(syndrome(word)<<32)
    return lower|((bin(lower).count("1")&1)<<38)


def masks():
    for count in (0,1,2):
        for bits in combinations(range(39),count):
            yield sum(1<<b for b in bits),count


def sweep(raw):
    lines=raw.decode("ascii").splitlines()
    check(raw.endswith(b"\n") and len(lines)==12497 and lines[0]=="addr mask raw data valid corr unc","Sweep size")
    index=0
    for addr,word in enumerate(WORDS):
        clean=encoded(word)
        for delta,n in masks():
            index+=1
            stored=clean^delta
            want=word if n<2 else stored&0xffffffff
            row=f"{addr:x} {delta:010x} {stored:010x} {want:08x} 1 {int(n==1)} {int(n==2)}"
            check(lines[index]==row,f"Sweep line {index+1}: expected {row}")
            check((syndrome(stored)==0)==(delta in (0,1<<38)),"Check columns")
            check((bin(stored).count("1")&1)==int(n==1),"Overall parity")
    check(index==12496 and sha(raw)=="5632e3963b7b7b4f489ffd9d98485ffde5b019f586df248c5f3491b1f4e5149e",
          "Unexpected sweep bytes")
    return f"MODEL PASS clean=16 single=624 double=11856 rows={index} sha256={sha(raw)}"


def trace(fault):
    ops=("reset write read flip read read flip read write flip read write flip read read reset read write read idle").split()
    injections={3:1,6:2,9:1<<32,12:1<<38}
    output=[]
    stored=None
    word=WORDS[3]
    clean=encoded(word)
    for tick,op in enumerate(ops):
        delta=injections.get(tick,0)
        valid=int(op=="read")
        if op=="reset":
            want=corr=unc=0
        elif op=="write":
            stored=clean
        elif op=="flip":
            stored ^= delta
        elif valid:
            count=bin(stored^clean).count("1")
            want=word if count<2 else stored&0xffffffff
            corr=int(count==1)
            unc=int(count==2)
        failure=fault and tick==13
        raw="xxxxxxxxxx" if stored is None else f"{stored:010x}"
        output.append(f"TRACE tick={tick} ns={16+10*tick} op={op} mask={delta:010x} raw={raw} valid={valid} "
                      f"data={want:08x} corr={0 if failure else corr} unc={unc} want={want:08x} wc={corr} wu={unc}")
        if failure:
            return output+["FATAL: timeline.sv:53: CORRECTED tick=13 data=a5a51234 got=0 expected=1",
                           "       Time: 146000  Scope: timeline.step"]
    return output+["TIMELINE PASS steps=20","timeline.sv:80: $finish called at 206000 (1ps)"]
