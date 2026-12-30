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
                ("Built simulation snapshot bar_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("BAR_BEGIN ns=0", "BAR_BEGIN ns=5"), ("threshold=2", "threshold=3"),
                ("data=a1", "data=00"), ("busy=1", "busy=0"),
                ("BAR_SRC ns=16", "BAR_SRC ns=15"),
                ("BAR_WAIT ns=22", "BAR_WAIT ns=21"),
                ("waiters=1", "waiters=0"), ("epoch=0", "epoch=1"),
                ("sent=", "sent=9"), ("seen=", "seen=9"), ("end_ns=", "end_ns=9"),
                ("SOURCE vendor/twoflop_sync.sv SHA256", "SOURCE vendor/unrelated.sv SHA256"),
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
                changes += [("[BAR_CHECK] invalid rendezvous", "[BAR_CHECK] spurious"),
                            ("[BAR_CHECK]     1", "[BAR_CHECK]     0"),
                            ("commit=1", "commit=0")]
            if key == "bar-count" and fault:
                changes += [("second_src=1", "second_src=0"), ("join=0", "join=1"),
                            ("BAR_RETURN ns=22", "BAR_RETURN ns=45")]
            if key == "bar-reuse" and fault:
                changes += [("auto=0", "auto=1"), ("early=1", "early=0"),
                            ("BAR_RETURN ns=106", "BAR_RETURN ns=135")]
            if key == "bar-reset" and fault:
                changes += [("stale=1", "stale=0"), ("cancelled=1","cancelled=0"),
                            ("epoch=1 start_epoch=0", "epoch=1 start_epoch=1"),
                            ("BAR_DROP ns=25", "BAR_DROP ns=15")]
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
    print(f"PASS barrierlab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
