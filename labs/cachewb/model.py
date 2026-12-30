"""Offline cache oracle. Compare the external bus, CPU returns and all written memory."""
from hashlib import sha256
from typing import NamedTuple

CONFIGS=[(w,256//w,4) for w in (1,2,4,8)]+[(w,2,n) for w in (1,2,4,8) for n in (2,8)]
DEMO=(1,2,4)
A,B=0x10,0x30
DATA=0xdeadbeef
SHOW=5


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def merge(old,new,mask):
    select=sum(255<<(8*i) for i in range(4) if mask>>i&1)
    return (old & ~select) | (new & select)


def initial(a):
    if a==A:
        return 0x11223344
    if a==B:
        return 0x55667788
    return (a*0x10101+0x4010203)&0xffffffff


def substitute(ages):
    # Descend into the less recently accessed HALF, then quarter, etc.
    # Timestamps implement tree-PLRU without any node bits from the RTL.
    if 0 in ages:
        return ages.index(0)
    lo,hi=0,len(ages)
    while hi-lo>1:
        mid=(lo+hi)//2
        if max(ages[lo:mid])<max(ages[mid:hi]):
            hi=mid
        else:
            lo=mid
    return lo


class Cycle(NamedTuple):
    rst_n:int
    req:int
    we:int
    addr:int
    data:int
    be:int
    mem:int
    wr:int
    base:int
    beat:int
    ack:int
    bus:int
    ready:int
    result:int
    hits:int
    misses:int
    wb:int


def plan(config,demo=False,mask=SHOW):
    ways,sets,words=config
    check(ways in (1,2,4,8) and all(n>=2 and not n&(n-1) for n in (sets,words)),"Illegal geometry")
    line=4*words
    stride=line*sets
    hits=misses=wb=bursts=0
    cpu={}
    backing={}
    tags=[[None]*ways for _ in range(sets)]
    ages=[[0]*ways for _ in range(sets)]
    dirty=set()
    cycles=[]

    def step(rst=1,request=None,transfer=None,ready=0,value=0):
        cycles.append(Cycle(rst,*(request or (0,)*5),*(transfer or (0,)*6),ready,value,hits,misses,wb))

    def burst(base,write):
        nonlocal bursts
        bursts+=1
        for k in range(words):
            a=base+4*k
            have=backing.get(a,initial(a))
            want=cpu.get(a,initial(a))
            if not write:
                check(have==want,"Refilling stale memory")
            value=want if write else have
            # Stretched first beat and gaps within each burst. Last refill
            # in the demo has four consecutive acknowledgements.
            stalls=(1+(write!=0) if k==0 else int(k==2 and bursts!=4)) if demo else ((bursts+3*k)%4)
            for q in range(stalls+1):
                step(transfer=(1,write,base,k,int(q==stalls),value))
            if write:
                backing[a]=value

    def access(addr,new=None,be=0):
        nonlocal hits,misses,wb
        check(0<=addr<=0xfffffffc and addr%4==0 and 0<=be<=15,"Bad CPU vector")
        base=addr-addr%line
        group=base//line%sets
        step(request=(1,int(new is not None),addr,new or 0,be))
        if base in tags[group]:
            hits+=1
            way=tags[group].index(base)
        else:
            misses+=1
            way=substitute(ages[group])
            old=tags[group][way]
            if old in dirty:
                wb+=1
                step()
                burst(old,1)
                dirty.remove(old)
            else:
                step()
            step()
            burst(base,0)
            tags[group][way]=base
        ages[group][way]=hits+misses
        actual=cpu.get(addr,initial(addr))
        if new is not None:
            cpu[addr]=merge(actual,new,be)
            dirty.add(base)
        step(ready=1,value=actual if new is None else 0)

    step(rst=0)
    if demo:
        access(A,DATA,mask)
        access(A)
        access(B)
        access(A)
    else:
        # Exercise the maximum tag, every way in first and last sets, all
        # byte enables at every offset, and demand a clean final memory image.
        for group in (0,sets-1):
            top=(1<<32)-stride+group*line
            bases=[top]+[group*line+k*stride for k in range(ways-1)]
            for base in bases:
                access(base,initial(base)^0xffffffff,15)
            for i in range(16):
                for k in range(words):
                    base=bases[(i+k)%ways]
                    addr=base+4*k
                    # Every selected byte actually changes, every other byte is preserved.
                    access(addr,cpu.get(addr,initial(addr))^0xffffffff,i)
                    access(addr)
            for i in range(3*ways+1):
                base=bases[(5*i+1)%ways] if i%3 else (ways+i)*stride+group*line
                addr=base+4*(i%words)
                access(addr,(0x608020f3+i*37)&0xffffffff,15)
                access(addr)
            for k in range(2*ways):
                access((10*ways+k)*stride+group*line)
        check(max(cpu)==0xfffffffc,"Missing top word")
        check(all(x not in dirty for x in cpu),"Not drained")
    step()
    check(not dirty and all(backing.get(a,initial(a))==v for a,v in cpu.items()),"Bad final reference image")
    return cycles


def vectors(cycles):
    return "".join(" ".join(format(v,'x') for v in row)+"\n" for row in cycles).encode()


def writes(cycles):
    return "".join(f"{r.base+4*r.beat:08x} {r.bus:08x}\n" for r in cycles if r.ack and r.wr).encode()


def stats(cycles):
    last=cycles[-1]
    return (f"ticks={len(cycles)} hits={last.hits} misses={last.misses} wb={last.wb} "
            f"beats={sum(r.ack for r in cycles)} waits={sum(r.mem-r.ack for r in cycles)}")


def receipt(config,cycles):
    ways,sets,words=config
    return (f"VERIFIED ways={ways} sets={sets} words={words} "
            f"vectors={sha256(vectors(cycles)).hexdigest()} writes={sha256(writes(cycles)).hexdigest()}")


def samples():
    return "".join(f"{m:04b} {initial(A):08x} {DATA:08x} {merge(initial(A),DATA,m):08x} "
                   f"{merge(initial(A),DATA,m):08x} {initial(B):08x}\n" for m in range(16)).encode()


def trace(fault=False):
    a,b=initial(A),initial(B)
    lines=[]
    for t,r in enumerate(plan(DEMO,True)):
        addr=B if fault and r.wr else r.base
        lines.append(f"TRACE tick={t} rst_n={r.rst_n} cpu={r.req} we={r.we} addr={r.addr:02x} "
                     f"data={r.data:08x} be={r.be:04b} mem={r.mem} wr={r.wr} base={addr:02x} "
                     f"beat={r.beat} ack={r.ack} bus={r.bus:08x}")
        if r.wr and r.ack and r.beat==0:
            if addr==A:
                a=r.bus
            else:
                b=r.bus
        lines.append(f"AFTER tick={t} ready={r.ready} value={r.result:08x} a={a:08x} b={b:08x} "
                     f"hits={r.hits} misses={r.misses} wb={r.wb}")
        if r.wr and r.ack and fault:
            break
    return "\n".join(lines)+"\n"
