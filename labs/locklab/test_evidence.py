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
                ("Built simulation snapshot lck_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("LCK_BEGIN ns=6", "LCK_BEGIN ns=5"),
                ("q=00", "q=ff"),
                ("LCK_PIN ns=15", "LCK_PIN ns=16"),
                ("old=00", "old=a5"),
                ("LCK_GRANT ns=10 who=A", "LCK_GRANT ns=10 who=B"),
                ("LCK_CHECK ns=16", "LCK_CHECK ns=15"),
                ("beats=", "beats=9"), ("errors=", "errors=9"), ("end_ns=", "end_ns=9"),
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
                changes += [("[LOCK_CHECK] read contract", "[LOCK_CHECK] spurious"),
                            ("[LOCK_CHECK]     1", "[LOCK_CHECK]     0"),
                            ("bad=1", "bad=0")]
            if key == "lck-child" and fault:
                changes += [("LCK_IDLE ns=20", "LCK_GRANT ns=20 who=C op=R"),
                            ("LCK_LIMIT ns=28 reads=0", "LCK_LIMIT ns=28 reads=1"),
                            ("linked=0", "linked=1")]
            if key == "lck-grab" and not fault:
                changes += [("kind=grab", "kind=lock"),
                            ("LCK_PIN ns=15 who=A", "LCK_PIN ns=15 who=C")]
            if key == "lck-pair" and fault:
                changes += [("LCK_RELEASE ns=17", "LCK_RELEASE ns=27"),
                            ("LCK_REQ ns=8 who=B op=W own=0 blocked=1",
                             "LCK_REQ ns=8 who=B op=W own=0 blocked=0")]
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
    print(f"PASS locklab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
