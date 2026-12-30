"""Generate external pin-level vectors from a byte-addressed model, without DUT internals."""
from collections import Counter

CTRL, STATUS, INT, SCRATCH, D0, D1, D2, D3, ID = range(0, 33, 4)
DATA = (D0, D1, D2, D3)
MAPPED = (CTRL, STATUS, INT, SCRATCH, *DATA, ID)


class Plan:
    def __init__(self):
        self.reg = {}
        self.lines = []
        self.stats = Counter()
        self.step(reset=1)

    def step(self, addr=0, write=0, value=0, mask=0, sel=0, en=0, wait=0, evt=0, reset=0):
        if reset:
            self.reg = dict.fromkeys(MAPPED, 0)
            self.reg[ID] = 0x5A0B0101
        r = self.reg
        count = bool(evt and r[CTRL] & 1)
        irq = int(r[INT] and r[CTRL] & 2 != 0)
        done = int(sel and en and not wait)
        err = int(done and addr not in MAPPED)
        rd = r[addr] if done and not write and not err else 0
        self.lines.append(f"{1-reset} {sel} {en} {write} {addr:03x} {value:08x} {mask:x} {evt} "
                          f"{1-wait} {err} {rd:08x} {irq}\n")
        self.stats.update(cycles=1, transfers=done, waits=wait, errors=err, events=int(count))
        if done and write and not err:
            if addr in (CTRL, SCRATCH, *DATA):
                old = bytearray(r[addr].to_bytes(4, "little"))
                for i, byte in enumerate(value.to_bytes(4, "little")):
                    if mask & (1 << i):
                        old[i] = byte
                r[addr] = int.from_bytes(old, "little")
                r[CTRL] &= 0xf3
            if addr == INT and (mask & 1) and (value & 1):
                r[INT] = 0
        if count:
            r[STATUS] = (r[STATUS] + 1) % 65536
            r[INT] = 1

    def transfer(self, addr, value=None, mask=15, evt=0):
        write = int(value is not None)
        args = (addr, write, value or 0, mask if write else 0, 1)
        self.step(*args)
        if not write and addr in DATA:
            self.step(*args, en=1, wait=1)
        self.step(*args, en=1, evt=evt)

    def summary(self):
        return " ".join(f"{k}={v}" for k, v in self.stats.items())


def timeline():
    p = Plan()
    tx = p.transfer
    tx(D0, 0x11223344)
    tx(D1, 0x55667788)
    tx(D0, 0xaabbccdd, 5)
    tx(D0)
    tx(D1)
    tx(CTRL, 3, evt=1)  # Same-edge enable is too late for this event.
    tx(STATUS)
    tx(INT, 1, evt=1)   # Hardware set wins over a simultaneous write-one clear.
    tx(INT)
    tx(INT, 1)
    tx(INT)
    tx(STATUS)
    tx(D0+1)
    p.step()
    return p


def sweep():
    p = Plan()
    tx = p.transfer
    # All 4096 byte addresses, both directions. Re-read every mapped word
    # after EACH illegal write so a transient alias cannot be hidden by a later write.
    for addr in MAPPED:
        tx(addr, 0x12345673 + addr)
    p.step(evt=1)
    for addr in range(4096):
        tx(addr, (addr * 0x10203041 + 0xeda15a07) & 0xffffffff)
        tx(addr)
        if addr not in MAPPED:
            for other in MAPPED:
                tx(other)
    # All strobes on each register, including RO and W1C. Distinct bytes
    # change in all four lanes. Check every word, not just the destination.
    for addr in MAPPED:
        for mask in range(16):
            tx(CTRL, 3)
            p.step(evt=1)
            tx(addr, 0x11223342)
            tx(addr, 0xaabbccfd, mask)
            for other in MAPPED:
                tx(other)
    p.step(reset=1)
    tx(CTRL, 3, evt=1)
    tx(STATUS)
    for _ in range(65535):
        p.step(evt=1)
    tx(STATUS)
    tx(INT, 1, evt=1)
    tx(STATUS)
    tx(INT)
    tx(CTRL, 0, evt=1)
    tx(STATUS)
    p.step(evt=1)
    tx(STATUS)
    tx(INT, 1)
    tx(INT)
    p.step(reset=1)
    for other in MAPPED:
        tx(other)
    p.step()
    return p
