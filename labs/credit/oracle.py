"""A queue and debt ledger derived from external handshakes only."""
from collections import deque
from itertools import product

CONFIGS = ((3,2),(1,1),(5,8),(8,8))
EMPTY = (0,0,0)


class Plan:
    def __init__(self, profile):
        self.depth,self.limit = CONFIGS[profile]
        self.queue = deque()
        self.debt = 0
        self.held = None
        self.rows = []
        self.accepted = self.sent = self.dropped = self.stalls = self.full_swaps = self.paired = 0

    def step(self, beat=None, ret=0, rst=0):
        q = self.queue
        credit = self.limit-self.debt
        send = bool(q and credit and not rst)
        ready = len(q)<self.depth or send
        push = bool(not rst and beat and ready)
        if ret and not (self.debt or send or rst):
            raise ValueError("illegal credit return")
        if self.held and self.held!=beat and not rst:
            raise ValueError("source changed a held beat")
        old = q[0] if send else EMPTY
        data,keep,last = beat or EMPTY
        self.rows.append(f"{rst} {int(bool(beat))} {data:08x} {keep:x} {last} {ret} {credit} {int(ready)} "
                         f"{int(send)} {old[0]:08x} {old[1]:x} {old[2]} {len(q)}\n")
        self.held = None
        if rst:
            self.dropped += len(q)
            q.clear()
            self.debt = 0
            return
        self.stalls += int(bool(beat and not ready))
        self.paired += int(bool(send and ret))
        self.full_swaps += int(bool(push and send and len(q)==self.depth))
        if send:
            q.popleft()
            self.sent += 1
            self.debt += 1
        if push:
            q.append(beat)
            self.accepted += 1
        elif beat:
            self.held = beat
        self.debt -= ret

    def summary(self):
        if self.queue or self.held or self.debt or self.accepted!=self.sent+self.dropped:
            raise ValueError("test did not drain")
        return (f"cycles={len(self.rows)} accepted={self.accepted} sent={self.sent} dropped={self.dropped} "
                f"stalls={self.stalls} swaps={self.full_swaps} paired={self.paired}")


def timeline():
    p = Plan(0)
    p.step(rst=1)
    for beat in [(0xa1,15,0),(0xa2,3,1),(0xb1,15,0),(0xb2,7,1),(0xc1,15,0)]:
        p.step(beat)
    c2 = (0xc2,1,1)
    p.step(c2)          # FIFO full, no credit.
    p.step(c2,ret=1)    # Return at this edge cannot make the current transfer fire.
    p.step(c2,ret=1)    # One beat in, one out, one credit consumed and one returned.
    p.step()
    p.step(ret=1)
    p.step(ret=1)
    p.step()
    p.step(ret=1)
    p.step((0xd1,15,0),ret=1)
    p.step((0xe1,7,1),rst=1)
    p.step((0xf1,5,1))
    p.step()
    p.step(ret=1)
    p.step()
    return p


def sweep(profile):
    p = Plan(profile)
    # Enumerate 4^6 source/return requests. A stalled source must keep
    # presenting the same data. Suppress requested returns with no debt.
    for case, history in enumerate(product(range(4),repeat=6)):
        p.step(rst=1)
        for n, choice in enumerate(history):
            tag = 16*case+n+1
            item = (tag, tag%15+1, tag%2) if choice&1 else None
            p.step(p.held or item,int(bool(choice&2 and p.debt)))
    p.step(rst=1)
    # The spec also permits an immediate credit return on a send edge.
    p.step((0x87543210,15,1))
    p.step(ret=1)
    # Long continuous sequences exercise wrap, different depth/credit limits,
    # and occasional flushes. The schedule is deterministic on every host.
    for n in range(16384):
        raw = 0x21000000+n
        beat = (raw,(n%15)+1,int(n%7==6)) if n%17!=6 else None
        p.step(p.held or beat,int(bool(p.debt and n%29>=14)),int(n%509==508))
    for _ in range(2*p.depth+2*p.limit+5):
        p.step(p.held,int(p.debt>0))
    if not (p.stalls and p.full_swaps and p.paired and p.dropped):
        raise ValueError("boundary not reached")
    return p
