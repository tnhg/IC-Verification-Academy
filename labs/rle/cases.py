"""Generate legal frame sequences, model the encoder and round-trip actual output."""
from hashlib import sha256
from itertools import groupby, product
from random import Random


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def limits():
    # Reusing a word across adjacent frames forces real frame boundaries.
    for n in [*range(1, 258), 509, 510, 511, 512]:
        yield [0x80000001] * n


def mixed():
    # Every nonempty ternary sequence through six samples.
    for size in range(1, 7):
        yield from product((0x00000000, 0xffffffff, 0x80000000), repeat=size)
    # Follow with 48 longer frames: both changing and repeating words across saturation.
    rng = Random(2026)
    lengths = (1, 2, 3, 4, 8, 15, 253, 254, 255, 256, 257)
    for _ in range(48):
        frame = []
        for _ in range(6):
            frame.extend([rng.getrandbits(32)] * lengths[rng.getrandbits(8) % len(lengths)])
        yield frame


def encode(frame):
    runs = []
    for word, group in groupby(frame):
        count = sum(1 for _ in group)
        for start in range(0, count, 255):
            runs.append((word, min(255, count - start)))
    for i, (word, count) in enumerate(runs):
        yield word, count, int(i == len(runs) - 1)


def format_runs(rows):
    return "".join(f"{word:08x} {count} {last}\n" for word, count, last in rows).encode("ascii")


class Case:
    def __init__(self, name):
        self.name = name
        self.frames = [tuple(f) for f in {"limits": limits, "mixed": mixed}[name]()]
        self.expect = [run for frame in self.frames for run in encode(frame)]
        self.samples = sum(map(len, self.frames))
        self.runs = len(self.expect)
        rng = Random(517)
        samples = []
        for frame in self.frames:
            for i, word in enumerate(frame):
                # A gap suppresses valid only before offering a new sample.
                gap = rng.getrandbits(2) if name == "mixed" and rng.getrandbits(3) < 2 else 0
                samples.append(f"{word:08x} {int(i+1 == len(frame))} {gap}\n")
        self.stimulus = "".join(samples).encode("ascii")
        self.stamp = (f"INPUT case={name} frames={len(self.frames)} samples={self.samples} "
                      f"sha256={sha256(self.stimulus).hexdigest()}")
        self.command = f"vvp -N replay.vvp +SAMPLES={self.samples} +RUNS={self.runs}"

    def check(self, actual):
        # Decode actual output independently. A misplaced last bit changes a frame
        # even if concatenating all samples would have produced the same words.
        rows, decoded, frame = [], [], []
        for line in actual.decode("ascii").splitlines():
            bits, count, last = line.split()
            word, n, flag = int(bits, 16), int(count), int(last)
            require(0 <= word <= 0xffffffff and 1 <= n <= 255 and flag in (0, 1), "Out-of-range record")
            rows.append((word, n, flag))
            require(len(rows) <= self.runs and len(decoded) < len(self.frames), "Extra output")
            frame.extend([word] * n)
            require(len(frame) <= len(self.frames[len(decoded)]), "Missing frame boundary")
            if flag:
                decoded.append(tuple(frame))
                frame = []
        require(not frame and decoded == self.frames, "Decoded frame or data mismatch")
        require(rows == self.expect and format_runs(rows) == actual, "Noncanonical split")
        return (f"ROUNDTRIP PASS case={self.name} frames={len(decoded)} samples={self.samples} "
                f"runs={len(rows)} count255={sum(n==255 for _,n,_ in rows)} "
                f"output_sha256={sha256(actual).hexdigest()}")
