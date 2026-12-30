"""Cross-check the stimulus histogram, the observed stream, and the SVA witness."""
import re

INJECTIONS = ("NONE", "FLIP_CHAR", "BAD_CSUM", "BAD_HEX", "NO_CSUM", "TRUNCATE", "TOO_LONG", "NO_TERM")
PATTERN = (r"tb_nmea_core: seed=(\d+) n=(\d+) err=30%  CLK=11059200 in=115200 out=(\d+) fifo=(\d+)\n"
           r"---- functional coverage ----\n"
           r"  messages   OTHER=(\d+) RMC=(\d+) HDT=(\d+) DPT=(\d+)\n"
           r"  terminator CRLF=(\d+) LF=(\d+) CR=(\d+)\n"
           r"  lat decimals 0\.\.5: (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)\n"
           r"  RMC with empty position: (\d+)\n"
           + "".join(r"  inject INJ_" + name + r" +(\d+)\n" for name in INJECTIONS)
           + r"---- result ----\n"
           r"  good (\d+)  bad (\d+)  repeated (\d+)  dropped\(ovf\) (\d+)\n"
           r"TEST PASSED\n- \.\./tb/tb_nmea_core\.sv:287: Verilog \$finish")
DIAGNOSTIC = r"(?i)%Error|%Fatal|%Warning|\b(?:warning|failed|failure|fail|error|timeout|aborting|traceback|(?<!-Wno-)fatal)\b"
FATAL = ("[65] %Fatal: probe.sv:15: Assertion failed in TOP.probe.a_hold_byte: HOLD_VIOLATION tick=5\n"
         "%Error: probe.sv:15: Verilog $stop\nAborting...\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clean(text):
    require(not re.search(DIAGNOSTIC, text), "Unexpected simulator diagnostic")


def check_suite(text):
    runs = list(re.finditer(PATTERN, text))
    require(len(runs) == text.count("TEST PASSED") == text.count("tb_nmea_core: seed=") == 19,
            "Incomplete or repeated coverage report")
    schedule = [(1, 2000), (1, 600)] + [(i, 1000) for i in range(1, 9)] + [(1, 20)] + [
        (i, 1000) for i in range(1, 9)]
    hist = []
    for r, (seed, n) in zip(runs, schedule):
        v = tuple(map(int, r.groups()))
        expected = (57600, 128) if n == 600 else (230400, 256)
        require(v[:4] == (seed, n, *expected), f"Incorrect settings for n={n} seed={seed}")
        bins = v[4:-4]
        good, bad, repeated, dropped = v[-4:]
        require(len(bins) == 22 and sum(bins[:4]) == sum(bins[4:7]) == sum(bins[14:]) == n,
                "Message, terminator selection or injection totals wrong")
        require(sum(bins[7:14]) == bins[1], "RMC accounting wrong")
        require(bins[14]+2 == good == repeated+dropped and bad == sum(bins[15:]), "Line counts wrong")
        require((n == 600) == (dropped > 0), "Unexpected overflow behavior")
        require(n == 20 or min(bins) > 0, "Some required bins not hit")
        hist.append(bins)
    # The original seed labels alone do not demonstrate that workloads changed.
    require(len(set(hist[11:])) == 8, "Supplemental simulator seeds have duplicate histograms")
    return (f"COVERAGE main={22-hist[0].count(0)}/22 wave={22-hist[10].count(0)}/22 "
            f"original_seed_histograms={len(set(hist[2:10]))}/8 "
            f"simulator_seed_histograms={len(set(hist[11:]))}/8")


def check_probe(text, fault):
    lines = [row for row in text.splitlines() if row.startswith("TRACE ")]
    length = 6 if fault else 26
    require(len(lines) == length, "Unexpected trace length")
    # Independent byte-level oracle. Check the actual inputs, then reconstruct every
    # visible head byte without consulting pointers or any other internal DUT signal.
    writes = {1: 0xa1, 2: 0xb2, 3: 0xc3, 7: 0xd4, 8: 0xe5, 9: 0xf6, 17: 0x7a, 20: 0x88, 23: 0x99}
    writes.update({i+12: 0x30+i for i in range(5)})
    committed, pending, reads = [], [], []
    overflow = False
    for tick, row in enumerate(lines):
        rst = int(tick in (0, 22))
        wr = int(tick in writes)
        data = writes.get(tick, 0)
        commit = int(tick in (3, 9, 16, 17, 20, 23))
        abort = int(tick == 8)
        ready = int(tick in (6, 18, 19, 24, 25) or 8 <= tick <= 16)
        valid = int(bool(committed))
        expected = committed[0] if valid else 0
        if fault and tick == 5:
            require(expected == 0xa1 and not ready and valid, "Invalid stall precondition")
            expected = 0xb2
        require(row == (f"TRACE tick={tick} rst={rst} wr={wr} in={data:02x} commit={commit} "
                        f"abort={abort} ready={ready} valid={valid} out={expected:02x} ovf={int(overflow)}"),
                f"Probe mismatch at tick {tick}: {row}")
        overflow = False
        if rst:
            committed.clear()
            pending.clear()
            continue
        if abort:
            pending.clear()
        if wr:
            pending.append(data)
        if commit:
            overflow = len(pending) + len(committed) > 4
            if not overflow:
                committed.extend(pending)
            pending.clear()
        if valid and ready:
            reads.append(committed.pop(0))
    if fault:
        require(text.count(FATAL) == 1 and "PROBE COMPLETED" not in text and "TEST PASSED" not in text,
                "Wrong assertion failure")
        clean(text.replace(FATAL, ""))
    else:
        require(reads == [0xa1, 0xb2, 0xc3, 0xe5, 0xf6, 0x7a, 0x99] and not committed and not pending,
                "Unexpected output sequence")
        require(text.count("PROBE COMPLETED ticks=26\n- probe.sv:61: Verilog $finish") == 1,
                "Missing completion")
        clean(text)
