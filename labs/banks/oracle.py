"""Pin-only reference for the 4-client, 4-bank, 256-word linear instance."""
from functools import lru_cache
from random import Random
import re
from contract import check,sha

LENGTH=13
STRESS=4096


def pack(fields,width):
    # Highest client goes on the left, so binary 0001 always denotes C0.
    return sum(value<<(i*width) for i,value in enumerate(fields))


def live(values):
    return sum(1<<i for i,value in enumerate(values) if value is not None)


class Oracle:
    def __init__(self):
        self.words={}
        self.wait={}
        self.lines=[]
        self.trace=[]
        self.pointers=[0]*4
        self.slots=[None]*4
        self.counters=[0]*3
        self.grants=0
        self.drains=0
        self.cancelled=0

    def cycle(self,new=None,ready=15,reset=False):
        # Map client -> (word address, value). None in place of value means read.
        tick=len(self.lines)
        if reset:
            self.cancelled+=sum(x is not None for x in self.slots)
            self.slots=[None]*4
            self.pointers=[0]*4
            self.counters=[0]*3
            self.wait.clear()
        ports=[None]*4
        for i,item in (new or {}).items():
            check(i not in self.wait,"Requester changed payload while waiting")
            self.wait[i]=item
        for i,item in self.wait.items():
            ports[i]=item
        valid=live(ports)
        we=sum(1<<i for i,(_,x) in self.wait.items() if x is not None)
        addrs=pack([p[0] if p else 0 for p in ports],8)
        writes=pack([(p[1] or 0) if p else 0 for p in ports],32)
        rv=live(self.slots)
        reads=pack([x or 0 for x in self.slots],32)
        stalled=rv & ~ready
        wins=0
        conflict=False
        if reset:
            self.wait.clear()
        else:
            for i,old in enumerate(self.slots):
                if old is not None and (ready>>i)&1:
                    self.drains+=1
                    self.slots[i]=None
            for bank in range(4):
                # Predict from the address and old response, with no DUT internals.
                want={i for i,(addr,_) in self.wait.items() if addr%4==bank and self.slots[i] is None}
                conflict|=len(want)>1
                if not want:
                    continue
                order=[(self.pointers[bank]+n)%4 for n in range(4)]
                client=next(i for i in order if i in want)
                self.pointers[bank]=(client+1)%4
                wins|=1<<client
                addr,value=self.wait.pop(client)
                if value is not None:
                    self.words[addr]=value
                    self.slots[client]=0
                else:
                    self.slots[client]=self.words[addr]  # An uninitialized read would fail here.
                self.grants+=1
        increments=(bin(wins).count("1"),int(conflict),int(bool(stalled)))
        self.counters=[min(0xffffffff,n+k) for n,k in zip(self.counters,increments)]
        a,c,s=self.counters
        rn=int(not reset)
        self.lines.append(" ".join(f"{x:x}" for x in (rn,valid,we,addrs,writes,ready,wins,rv,reads,a,c,s)))
        if tick<LENGTH:
            self.trace.append(f"TRACE tick={tick} rst_n={rn} valid={valid:04b} we={we:04b} addr={addrs:08x} "
                 f"wdata={writes:032x} rr={ready:04b} rv={rv:04b} rdata={reads:032x} grant={wins:04b} expect={wins:04b}")
            self.trace.append(f"AFTER tick={tick} accepts={a} conflict={c} stall={s}")
        return wins

    def drain(self):
        for _ in range(6):
            if not self.wait and not live(self.slots):
                return
            self.cycle()
        raise ValueError("Failed to drain")


@lru_cache(maxsize=1)
def vectors():
    o=Oracle()
    o.cycle(reset=True)
    o.cycle({i:(i,0xa0+i*0x11) for i in range(4)})  # Four independent writes.
    o.cycle({0:(0,None),1:(0,None),2:(0,None),3:(3,None)})
    o.cycle({1:(1,None)})                       # C0 and C2 still request word 0.
    o.cycle({2:(2,None)})                       # C0 wins bank 0.
    o.cycle({0:(1,None),1:(4,0xe4)},ready=14)   # C0 cannot replace the stalled A0 with B1.
    o.cycle({1:(4,None)},ready=14)              # Bank 0 reused while C0 must hold A0.
    o.cycle(ready=14)
    o.cycle()                                   # Drain A0 and accept the held request together.
    o.cycle({3:(0,0xf0)})                       # C0 gets B1. C3 writes F0.
    o.cycle({2:(0,0xcf)},reset=True)            # Drop C3 ACK and reject C2. F0 survives.
    o.cycle({1:(0,None)})
    o.cycle()
    check(len(o.lines)==LENGTH,"Trace length")
    # Every possible initial priority and requester subset, independently for each bank.
    cases=0
    for bank in range(4):
        for start in range(4):
            for subset in range(16):
                previous=(start+3)%4
                o.cycle({previous:(bank,None)})
                check(o.pointers[bank]==start,"Pointer setup")
                o.cycle({i:(bank,None) for i in range(4) if (subset>>i)&1})
                o.drain()
                cases+=1
    for base in range(0,256,4):
        o.cycle({i:(base+i,0x50a50000|base+i) for i in range(4)})
    o.drain()
    rng=Random(2204)
    for _ in range(STRESS):
        new={i:(rng.randrange(256), rng.getrandbits(32) if rng.randrange(4)==0 else None)
             for i in range(4) if i not in o.wait and rng.randrange(4)!=0}
        o.cycle(new,ready=rng.randrange(16))
    o.drain()
    o.cycle(reset=True)
    for base in range(0,256,4):
        o.cycle({i:(base+3-i,None) for i in range(4)})
    o.drain()
    check(o.cancelled==1 and o.grants==o.drains+o.cancelled and cases==256,"Reference conservation")
    return "\n".join(o.lines)+"\n",o.trace,f"ORACLE PASS cycles={len(o.lines)} grants={o.grants} drains={o.drains} cancelled=1"


def make_vectors():
    return vectors()[0]


def validate_probe(raw,fault):
    stim,expected,done=vectors()
    check(f"VECTORS {len(stim.splitlines())} sha256={sha(stim.encode())}\n" in raw,"Reference vectors")
    body=raw.split("$ ./obj_dir/Vprobe\n")[1]
    trace=[l for l in body.splitlines() if l.startswith(("TRACE ","AFTER "))]
    if fault:
        actual=expected[:11]
        check("grant=0010 expect=0010" in actual[-1],"Reference stoppage")
        actual[-1]=actual[-1].replace("grant=0010","grant=0011")
        check(trace==actual and body.startswith("\n".join(actual)+"\n") and
              body.count("BANKS_SLOT tick=5 C0 grant=0011 expected=0010 stalled=0001")==1 and
              body.count("%Fatal:")==1 and body.count("%Error:")==1 and "ORACLE PASS" not in body and
              body.endswith("EXIT 1\n"),"First bad handshake")
    else:
        check(trace==expected and body.startswith("\n".join(expected)+"\n"+done+"\n") and
              "BANKS_SLOT" not in body and body.endswith("EXIT 0\n"),"Probe transcript")
