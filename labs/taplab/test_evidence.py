"""Negative evidence tests. Mutate transcripts in memory only."""
from audit import ROOT, audit, check, expected, load_cases, pair, require


def reject(fn, name):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Accepted damaged evidence: " + name)


def main():
    n = 0
    for case in load_cases():
        audit(case)
        key = case["id"]
        logs = [(ROOT / case[path]).read_text(encoding="utf8") for path in ("log", "faultLog")]
        for fault, log in enumerate(logs):
            rows = expected(key, bool(fault))
            changes = [
                ("EXIT 0", "EXIT 1"), ("-sv_seed 1", "-sv_seed 9"),
                ("Built simulation snapshot tap_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("TAP_BEGIN ns=0", "TAP_BEGIN ns=5"), ("in_links=2", "in_links=0"),
                ("din=a0000000", "din=00000000"), ("port=I", "port=O"),
                ("TAP_PIN ns=15", "TAP_PIN ns=16"),
                ("TAP_RAW ns=25", "TAP_RAW ns=24"),
                ("TAP_FIFO ns=5", "TAP_FIFO ns=15"), ("in_seen=1", "in_seen=0"),
                ("route_bad=", "route_bad=9"), ("order_bad=", "order_bad=9"), ("end_ns=", "end_ns=9"),
                ("Vivado Simulator v2023.2", "Vivado Simulator v2024.1"),
                ("xsim v2023.2", "xsim v2024.1"),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"),
                ("UVM_WARNING :    0", "UVM_WARNING :    1"),
                ("UVM-1.2", "UVM-unknown"), ("[UVM/COMP/NAMECHECK]", "[NAMECHECK]"),
                ("UVM_ERROR :", "UVM_ERROR fixture.sv(1) [OTHER] unplanned\nUVM_ERROR :"),
                ("UVM_WARNING :", "WARNING: unexpected\nUVM_WARNING :"),
                ("$finish called at time", "Fatal: WATCHDOG\n$finish called at time"),
            ]
            # Independently alter each observed value, even when the last comparison passes.
            for row in rows:
                changes += [(row+"\n", ""), (row+"\n", (row+"\n")*2)]
                for token in row.split()[1:]:
                    changes.append((row, row.replace(token, token+"x", 1)))
            for a,b in zip(rows[:-2], rows[1:-1]):
                changes.append((a+"\n"+b, b+"\n"+a))
            if fault:
                changes += [("[TAP_CHECK] observation path", "[TAP_CHECK] spurious"),
                            ("[TAP_CHECK]     1", "[TAP_CHECK]     0"),
                            ("bad=1", "bad=0")]
            if key == "tap-order" and fault:
                changes += [("order=IO", "order=OI"), ("paired=3 extra=0", "paired=2 extra=1"),
                            ("extra=1 cancel=0 pending=1", "extra=0 cancel=0 pending=0")]
            if key == "tap-route" and fault:
                changes += [("out_links=1", "out_links=2"), ("out_seen=2", "out_seen=0"),
                            ("in_fifo=2 out_fifo=0", "in_fifo=2 out_fifo=2")]
            if key == "tap-reset" and fault:
                changes += [("cross=1", "cross=0"), ("cancel=2","cancel=1"),
                            ("epoch=1 rst=1", "epoch=1 rst=0"),
                            ("held=1 held_epoch=0", "held=0 held_epoch=-1")]
            for old, new in changes:
                altered = log.replace(old, new, 1)
                require(altered != log, "Missing test target: " + old)
                reject(lambda: check(key, bool(fault), altered), old)
                n += 1
        reject(lambda: pair(case, logs[::-1]), "swapped runs")
        altered = logs[1].replace("Using 4 slave threads.", "Using 4 slave threads.\nOther build")
        require(altered != logs[1], "Missing compilation header")
        reject(lambda: pair(case, [logs[0],altered]), "unrelated builds")
        n += 2
    print(f"PASS taplab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
