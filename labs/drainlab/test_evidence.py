"""Damage evidence in memory only. Every edit must fail independent verification."""
from audit import ROOT, audit, check, expected, load_cases, pair, require


def reject(fn, reason):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Accepted damaged evidence: " + reason)


def main():
    n = 0
    for case in load_cases():
        audit(case)
        key = case["id"]
        logs = [(ROOT / case[name]).read_text(encoding="utf8") for name in ("log", "faultLog")]
        for fault, log in enumerate(logs):
            rows = expected(key, bool(fault))
            first = next(x for x in rows if x.startswith("DRN_EDGE"))
            last = next(x for x in rows if x.startswith("DRN_TOP"))
            changes = [
                ("EXIT 0", "EXIT 1"), ("-sv_seed 1", "-sv_seed 9"),
                ("Built simulation snapshot drn_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("DRN_BEGIN ns=0", "DRN_BEGIN ns=1"),
                ("DRN_CFG ns=0 at=", "DRN_CFG ns=0 at=wrong"),
                ("delay_ns=8", "delay_ns=7"),
                (first, first.replace("a=1", "a=0")),
                (first, first.replace("op=raise", "op=drop")),
                ("ns=4 op=drop", "ns=3 op=drop"),
                ("data=35", "data=36"),
                ("parent_total=", "parent_total=0"),
                (last, last.replace("total=0", "total=1")),
                ("wrong=0", "wrong=1"),
                ("end_ns=", "end_ns=9"),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"),
                ("UVM_WARNING :    0", "UVM_WARNING :    1"),
                ("UVM-1.2", "UVM-unknown"), ("[UVM/COMP/NAMECHECK]", "[NAMECHECK]"),
                ("UVM_ERROR :", "UVM_ERROR fixture.sv(1) [OTHER] unplanned\nUVM_ERROR :"),
                ("UVM_WARNING :", "WARNING: unexpected\nUVM_WARNING :"),
                ("$finish called at time", "Fatal: WATCHDOG\n$finish called at time"),
            ]
            # Delete, duplicate and swap rows independently, including same-time events.
            for row in rows:
                changes += [(row+"\n", ""), (row+"\n", (row+"\n")*2)]
            for a,b in zip(rows[:-2], rows[1:-1]):
                changes.append((a+"\n"+b, b+"\n"+a))
            if fault:
                changes += [("[DRAIN_CHECK] incomplete", "[DRAIN_CHECK] spurious"),
                            ("[DRAIN_CHECK]     1", "[DRAIN_CHECK]     0"),
                            ("pending=1 wrong", "pending=0 wrong")]
            else:
                changes += [("expected=35", "expected=36"), ("actual=35", "actual=36")]
            if key == "drn-overlap":
                changes += [("ns=11 at=B", "ns=12 at=B"), ("ns=12 at=A", "ns=11 at=A")]
            if key == "drn-rearm":
                changes += [("ns=9 op=raise at=", "ns=9 op=raise at=B"),
                            ("DRN_TOP", "DRN_ALL ns=12 at=A from=A parent_total=1\nDRN_TOP")]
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
    print(f"PASS drainlab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
