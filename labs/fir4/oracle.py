"""Integer convolution and an order queue. Does not import the DUT or upstream model."""
from collections import deque
from itertools import product

# reset, source valid, raw Q1.15 input, sink ready
DEMO = [
    (1,0,0,1), (0,1,8,1), (0,1,-4,1),
    (0,1,16,0), (0,1,16,0), (0,1,16,1),
    (0,1,0,1), (0,0,0,0), (0,0,0,1), (0,0,0,1),
    (1,0,0,1), (0,1,-1,1), (0,0,0,1), (0,0,0,1), (0,0,0,1),
]
LEVELS = (-32768, -32767, -1, 0, 1, 32766, 32767)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class Oracle:
    def __init__(self, trace=False, mutant=False):
        self.q = deque()
        self.lines = []
        self.trace = []
        self.history = [0,0,0]
        self.explain = trace
        self.mutant = mutant
        self.hardware_history = [0,0,0]  # diagnostic prediction only
        self.last_raw = self.last_y = 0
        self.pushed = self.popped = self.blocked = self.held = self.flushed = 0
        self.pending = None
        self.diff = []
        self.events = set()
        self.resets = set()

    def sample(self, rst, iv, x, ready):
        t = len(self.lines)
        before = len(self.q)
        require(not self.pending or rst or (iv and self.pending == (x,)), "source changed before accept")
        valid = int(not rst and before > 0 and self.q[0][0] <= t)
        pop = valid & ready
        ir = int(not rst and (before < 2 or pop))
        push = ir & iv
        self.pending = (x,) if iv and not ir and not rst else None
        w = self.q[0][1] if valid else 0
        if valid:
            self.last_raw = self.q[0][2] * 4096
            self.last_y = self.last_raw // 32768
        raw, y = self.last_raw, self.last_y
        self.lines.append(f"{rst} {iv} {x} {ready} {ir} {valid} {w}\n")
        if self.explain:
            self.trace.append(f"TRACE tick={t} rst={rst} iv={iv} x={x} ir={ir} push={push} ov={valid} ordy={ready} pop={pop} raw={raw} y={y} exp_w={w} exp_y={w//8}")
            if valid and (w*4096 != raw or w//8 != y):
                self.diff.append(t)
                self.trace.append(f"MISMATCH tick={t} pop={pop} raw={raw} expected_raw={w*4096} y={y} expected_y={w//8}")
        if rst:
            self.resets.add(before)
            self.flushed += before
            self.q.clear()
            self.history = [0,0,0]
            self.hardware_history = [0,0,0]
            self.last_raw = self.last_y = 0
        else:
            self.events.add((before, valid, iv, ready))
            self.held += valid and not ready
            self.blocked += iv and not ir
            if pop:
                self.q.popleft()
                self.popped += 1
            if push:
                def weighted(h):
                    return sum(a*b for a,b in zip((1,3,3,1),[x]+h))
                self.q.append((t+2,weighted(self.history),weighted(self.hardware_history)))
                self.history = [x]+self.history[:2]
                self.pushed += 1
            if push or (self.mutant and iv and not ir):
                self.hardware_history = [x]+self.hardware_history[:2]
        if self.explain:
            a,b,c = self.hardware_history
            self.trace.append(f"AFTER tick={t} z1={a} z2={b} z3={c} v1={int(push or len(self.q)==2)} v2={int(len(self.q)>push)}")

    def summary(self):
        require(not self.pending and not self.q and self.popped + self.flushed == self.pushed, "unfinished probe")
        first = self.diff[0] if self.diff else -1
        return (f"PROBE rows={len(self.lines)} accepted={self.pushed} retired={self.popped} "
                f"blocked={self.blocked} stalled={self.held} mismatches={len(self.diff)} first={first}")


def plan(fault=False):
    m = Oracle(True, fault)
    for row in DEMO:
        m.sample(*row)
    # Freeze only the opening ticks. All further rows remain strictly checked at runtime.
    m.explain = False
    if fault:
        return m
    for packet in product(LEVELS,repeat=4):
        m.sample(1,0,0,1)
        for sample in packet:
            m.sample(0,1,sample,1)
        m.sample(0,0,0,1)
        m.sample(0,0,0,1)
    # 3 occupancies, 5 reset locations (including none), all 4^4 request/ready schedules.
    # A request already blocked takes precedence over the next offer, unless reset.
    for fill, reset, choices in product(range(3),range(5),product(range(4),repeat=4)):
        m.sample(1,0,0,1)
        for k in range(fill):
            m.sample(0,1,99-k,0)
        for k, bits in enumerate(choices):
            rst = int(reset == k)
            iv,x = (1,m.pending[0]) if m.pending and not rst else (bits>>1, (-1)**k * (k+7))
            m.sample(rst,iv,x,bits&1)
        if m.pending:
            m.sample(0,1,m.pending[0],1)
        for _ in range(2):
            m.sample(0,0,0,1)
    expect = {(n,v,i,r) for n,v in [(0,0),(1,0),(1,1),(2,1)] for i,r in product((0,1),repeat=2)}
    require(m.events == expect and m.resets == {0,1,2}, "missing boundary event")
    return m
