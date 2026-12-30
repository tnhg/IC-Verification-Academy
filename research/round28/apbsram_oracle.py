"""Independent event replay for 600,000 APB SRAM stimulus decisions. No HDL or simulation tools."""
from collections import Counter
import json
from pathlib import Path
from time import monotonic

HOME=Path(__file__).resolve().parents[2]/'labs'/'apbsram'
FULL=(1<<32)-1

def advance(x):
    x=(x ^ (x<<13)) & FULL
    x^=x>>17
    return (x ^ (x<<5)) & FULL

def clocks(seed):
    # Expand the original testbench into every monitored rising edge,
    # including SETUP, idle clocks, and the gaps around asynchronous reset.
    reg=(0,4,4,4,8,12,16,20)
    x=advance((seed*0x9e3779b1+12345)&FULL) or 1
    def apb(addr,word=None):
        yield None
        yield (addr & 252,word)
    for _ in range(3000):
        op=advance(x)
        param=advance(op)
        x=advance(param)
        sel=(op%128)%100
        z=param%8
        if sel<25:
            yield from apb(0,[3,7,1,5,0,2,6,x][z])
        elif sel<40:
            yield from apb(8,x if param%16==0 else x%16)
        elif sel<50:
            yield from apb(12,[FULL,0,x,x][param%4])
        elif sel<58:
            yield from apb(4,x if not z else x%8)
        elif sel<80:
            yield from apb(reg[z])
        elif sel<86:
            a=param&252
            yield from apb(a if a>20 else a+24)
        elif sel<90:
            yield from apb([16,20,x,x][param%4],x)
        elif sel<93:
            yield from apb(x,param if param%2 else None)
        elif sel<95:
            yield 'reset-after-edge'
            yield None
        elif sel<98:
            if x%2:
                yield from apb(0,1)
            yield from apb(0,7 if z%2 else 3)
            yield from [None]*(z//2)
            a,w=[(4,2),(4,6),(4,None),(8 if x&2 else 12,x)][(param//8)%4]
            yield from apb(a,w)
        else:
            yield from [None]*(1+param%4)
        if not (x&0x300):
            yield from [None]*(1+(x//1024)%4)
    yield from [None]*10


def count(seed):
    ev=Counter(dict.fromkeys('checks ops start_ok start_err_en start_err_busy ignored_busy setclr_done reset_busy pslverr rdata_reads'.split(),0))
    latched={0:0,8:0,12:0}
    mask={0:4,8:1023,12:FULL}
    remaining=enabled=0
    for action in clocks(seed):
        ev['checks']+=2
        busy=remaining>0
        finishing=(remaining==1)
        if busy:
            remaining-=1
        if finishing:
            ev['ops']+=1
        if action is None:
            continue
        if action=='reset-after-edge':
            if remaining:
                ev['reset_busy']+=1
            remaining=enabled=0
            latched=dict.fromkeys(latched,0)
            continue
        a,w=action
        if w is None:
            ev['checks']+=1
            if a==16:
                ev['rdata_reads']+=1
        if a>20 or a in [16,20] and w is not None:
            ev['pslverr']+=1
        if w is None:
            continue
        if a==0:
            if w&2:
                if not enabled:
                    ev['start_err_en']+=1
                elif busy:
                    ev['start_err_busy']+=1
                else:
                    ev['start_ok']+=1
                    remaining=3
            enabled=w&1
        if a==4 and w&2 and finishing:
            ev['setclr_done']+=1
        if a in latched:
            value=w&mask[a]
            if busy and value!=latched[a]:
                ev['ignored_busy']+=1
            if not busy:
                latched[a]=value
    assert remaining==0
    return dict(seed=seed,**ev)

if __name__=='__main__':
    t=monotonic()
    rows=json.loads((HOME/'logs/trials.json').read_text(encoding='utf8'))
    total=Counter()
    for seed,row in enumerate(rows,1):
        computed=count(seed)
        assert row==computed,(seed,{k:(row[k],v) for k,v in computed.items() if v!=row[k]})
        total.update({k:v for k,v in computed.items() if k!='seed'})
    print('PASS',len(rows),'seeds x 3000 decisions, 10 counters per seed, time',round(monotonic()-t,2))
    print(dict(total))
    print('No reset while busy:',[r['seed'] for r in rows if r['reset_busy']==0])
