"""Reference driver. A packet stays offered until its own input handshake."""
from hashlib import sha256
from itertools import product
from random import Random


class Driver:
    def __init__(self):
        self.pending = [None, None]  # per source, (destination, data)
        self.queue = [None, None]    # per output, (source, data)
        self.rows = []
        self.next_word = 0
        self.accepted = self.delivered = self.discarded = 0
        self.conflicts = self.holds = self.refills = 0
        self.tick(0, reset=True)

    def offer(self, src, dest):
        if self.pending[src] is not None or dest not in (0, 1):
            raise ValueError("Offer must use an idle source and a real destination")
        self.next_word += 1
        self.pending[src] = (dest, self.next_word)

    def tick(self, ready, reset=False):
        if reset and (any(self.pending) or ready):
            raise ValueError("This driver resets between requests with outputs stalled")
        iv = sum(1 << s for s,v in enumerate(self.pending) if v is not None)
        dest = sum(v[0] << s for s,v in enumerate(self.pending) if v is not None)
        ov = sum(1 << p for p,v in enumerate(self.queue) if v is not None)
        tag = sum(v[0] << p for p,v in enumerate(self.queue) if v is not None)
        inputs = [v[1] if v is not None else 0 for v in self.pending]
        outputs = [v[1] if v is not None else 0 for v in self.queue]
        take = 0
        # First retire old packets. Then allocate each available output to
        # the lowest numbered requesting input. New data appears next cycle.
        for port, packet in enumerate(self.queue):
            if reset:
                self.discarded += int(packet is not None)
                self.queue[port] = None
                continue
            if packet is not None:
                if not (ready & (1 << port)):
                    self.holds += 1
                    continue
                self.delivered += 1
                self.queue[port] = None
            choices = [s for s,v in enumerate(self.pending) if v and v[0] == port]
            if choices:
                self.conflicts += int(len(choices) == 2)
                self.refills += int(packet is not None)
                source = min(choices)
                take |= 1 << source
                self.queue[port] = (source, self.pending[source][1])
                self.pending[source] = None
                self.accepted += 1
        fields = [int(reset), iv, dest, *inputs, ready, take, ov, tag, *outputs]
        self.rows.append(" ".join(f"{v:x}" for v in fields))

    def drain(self):
        for _ in range(4):
            self.tick(3)
            if not any(self.pending) and not any(self.queue):
                self.tick(3)  # observe an actual empty cycle
                return
        raise ValueError("Reference did not drain")

    def finish(self):
        if (self.delivered + self.discarded != self.accepted or self.next_word != self.accepted
                or any(self.pending) or any(self.queue) or self.next_word >= 65536):
            raise ValueError("Unaccounted packet")
        return ("\n".join(self.rows)+"\n").encode("ascii")

    def receipt(self, case):
        data = self.finish()
        return (f"VECTORS case={case} cycles={len(self.rows)} accepted={self.accepted} "
                f"delivered={self.delivered} discarded={self.discarded} conflicts={self.conflicts} "
                f"holds={self.holds} refills={self.refills} sha256={sha256(data).hexdigest()}")

    def verdict(self):
        return (f"REPLAY PASS cycles={len(self.rows)} accepted={self.accepted} "
                f"delivered={self.delivered} discarded={self.discarded}")


def matrix():
    # 9 old output configurations x 9 legal offers x 4 ready masks.
    choices = (None, 0, 1)
    d = Driver()
    for old0, old1, src0, src1, ready in product(choices, choices, choices, choices, range(4)):
        for port, prior_src in enumerate((old0, old1)):
            if prior_src is not None:
                d.offer(prior_src, port)
                d.tick(0)
        for source, dest in enumerate((src0, src1)):
            if dest is not None:
                d.offer(source, dest)
        d.tick(ready)
        d.drain()
    return d


def pressure():
    d = Driver()
    # Reset with two undelivered packets, then force a 16-cycle priority conflict.
    d.offer(0, 0)
    d.offer(1, 1)
    d.tick(0)
    d.tick(0)
    d.tick(0, reset=True)
    d.offer(1, 0)
    for _ in range(16):
        d.offer(0, 0)
        d.tick(3)
    d.drain()
    rng = Random(2026)
    for t in range(2048):
        for src, threshold in enumerate((6, 5)):
            if d.pending[src] is None and rng.getrandbits(3) < threshold:
                d.offer(src, 0 if t % 32 < 8 else rng.getrandbits(1))
        ready = rng.getrandbits(2)
        if t % 64 < 8:
            ready &= 2
        d.tick(ready)
    d.drain()
    return d
