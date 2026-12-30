"""Reference queue and bounded input plans. No dependency on the RTL pointer logic."""
from collections import deque
from hashlib import sha256
from itertools import product
from random import Random


class Plan:
    def __init__(self, name, depth):
        self.name, self.depth = name, depth
        self.q = deque()
        self.dout = 0
        self.rows = bytearray()
        self.observations = bytearray()
        self.cycles = self.groups = self.writes = self.reads = self.dropped = 0
        self.reject_w = self.reject_r = self.dual = self.reset_live = 0

    def step(self, wr, rd, word=0, reset=False, observe=None):
        # Decide both permissions from the same pre-edge occupancy.
        old = len(self.q)
        if reset:
            self.reset_live += int(old > 0)
            self.dropped += old
            self.q.clear()
            self.dout = 0
        else:
            push = wr and old < self.depth
            pop = rd and old > 0
            self.reject_w += int(wr and not push)
            self.reject_r += int(rd and not pop)
            self.dual += int(push and pop)
            if pop:
                self.dout = self.q.popleft()
                self.reads += 1
            if push:
                self.q.append(word)
                self.writes += 1
        self.cycles += 1
        controls = 4*int(not reset) + 2*wr + rd
        self.rows.extend(f"{controls} {word:02x} {len(self.q)} {self.dout:02x} {int(observe is not None)}\n".encode())
        if observe is not None:
            # This one optional observation is for the depth-4 diagnostic cross.
            rp = observe
            wp = (rp + old) % 8
            self.observations.extend(
                f"{rp} {wp} {old} {controls:03b} {word:02x} {len(self.q)} {self.dout:02x}\n".encode())

    def begin(self):
        self.groups += 1
        self.step(0, 0, reset=True)

    def drain(self):
        while self.q:
            self.step(0, 1)
        self.step(0, 1)  # hold previous data when already empty

    def seal(self):
        if self.q or self.writes != self.reads+self.dropped:
            raise ValueError("Undrained reference queue")
        if min(self.reject_w, self.reject_r, self.dual, self.reset_live) < 1:
            raise ValueError("Missing control corner")
        self.stamp = (f"PLAN {self.name} depth={self.depth} groups={self.groups} cycles={self.cycles} "
                      f"inputs_and_expected_sha256={sha256(self.rows).hexdigest()}")
        self.result = (f"REPLAY PASS depth={self.depth} cycles={self.cycles} writes={self.writes} reads={self.reads} "
                       f"discarded={self.dropped} reject_w={self.reject_w} reject_r={self.reject_r} "
                       f"dual={self.dual} reset_live={self.reset_live}")
        return self


def short():
    p = Plan("short", 2)
    # A write carries one of two distinct byte values. Reset drives both requests high.
    alphabet = [(0, 0, 0, False), (0, 1, 0, False), (1, 1, 0xff, True)]
    alphabet += [(1, rd, x, False) for rd, x in product(range(2), (0x00, 0xa5))]
    for sequence in product(alphabet, repeat=5):
        p.begin()
        for operation in sequence:
            p.step(*operation)
        p.drain()
    return p.seal()


def matrix():
    p = Plan("matrix", 4)
    for rp, occupancy, rst_n, wr, rd in product(range(8), range(5), range(2), range(2), range(2)):
        p.begin()
        for i in range(rp):
            p.step(1, 0, 0x90+i)
            p.step(0, 1)
        for i in range(occupancy):
            p.step(1, 0, 0x30+i)
        p.step(wr, rd, 0xee, reset=not rst_n, observe=rp)
        p.drain()
    return p.seal()


def pressure():
    p, rng = Plan("pressure", 16), Random(2026)
    p.begin()
    for t in range(8192):
        phase = t % 128
        wr, rd = rng.getrandbits(1), rng.getrandbits(1)
        if phase < 22:
            wr, rd = 1, 0
        elif phase < 45:
            wr, rd = 1, 1
        elif phase < 68:
            wr, rd = 0, 1
        p.step(wr, rd, rng.getrandbits(8), reset=t % 521 == 18)
    p.drain()
    return p.seal()


PLANS = (short, matrix, pressure)
