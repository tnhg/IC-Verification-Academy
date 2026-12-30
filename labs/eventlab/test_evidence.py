"""Corrupt each event path without changing the on-disk transcripts."""
from audit import ROOT, audit, check, load_cases, pair, require


def reject(fn, why):
    try:
        fn()
    except ValueError:
        return
    raise ValueError("Invalid evidence accepted: " + why)


def tests():
    count = 0
    for case in load_cases():
        key = case["id"]
        audit(case)
        logs = [(ROOT / case[name]).read_text(encoding="utf8") for name in ("log", "faultLog")]
        for fault, log in enumerate(logs):
            rows = check(key, bool(fault), log)
            first = next(r for r in rows if r.startswith("EVT_READ "))
            changes = [
                ("EXIT 0", "EXIT 2"), ("-sv_seed 1", "-sv_seed 3"),
                ("Built simulation snapshot evt_lab", "Snapshot missing"),
                ("EVT_BEGIN ns=0", "EVT_BEGIN ns=1"),
                ("EVT_PULSE ns=5", "EVT_PULSE ns=6"),
                ("EVT_PULSE ns=15 n=2 data=3c", "EVT_PULSE ns=15 n=2 data=a5"),
                (first + "\n", ""), (first, first.replace("n=1", "n=2")),
                (first, first[:-2] + "ff"),
                (rows[-1], rows[-1] + "\n" + rows[-1]),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"),
                ("UVM_WARNING :    0", "UVM_WARNING :    1"),
            ]
            if fault:
                changes.append(("[EVT_CHECK] unexpected", "[WRONG_CHECK] unexpected"))
            if key == "evt-slice":
                changes += [("EVT_DEADLINE ns=9", "EVT_DEADLINE ns=8"),
                            ("EVT_WAKE ns=", "EVT_WAKE ns=0"),
                            ("EVT_WAIT ns=5", "EVT_WAIT ns=4")]
            if key == "evt-data":
                changes += [("EVT_FETCH ns=21", "EVT_FETCH ns=20"),
                            ("EVT_STORE ns=15 depth=", "EVT_STORE ns=15 depth=9"),
                            ("EVT_READ ns=21", "EVT_READ ns=22")]
            if key == "evt-reset":
                changes += [("EVT_STATE ns=8 on=1", "EVT_STATE ns=8 on=0"),
                            ("has_data=1", "has_data=0"),
                            ("EVT_WAIT ns=10 api=wait_on", "EVT_WAIT ns=10 api=wait_trigger")]
            for old, new in changes:
                altered = log.replace(old, new, 1)
                require(log != altered, "Missing test target: " + old)
                reject(lambda: check(key, bool(fault), altered), old)
                count += 1
        reject(lambda: pair(case, logs[::-1]), "swapped normal and fault")
        count += 1
    print(f"PASS eventlab evidence: 6 originals accepted, {count} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    tests()
