"""Exercise the independent checker with in-memory edits, without invoking XSim."""
from audit import ROOT, audit, check, load_cases, pair, require


def reject(fn, why):
    try:
        fn()
    except ValueError:
        return
    raise ValueError("Invalid FIFO evidence accepted: " + why)


def tests():
    count = 0
    for case in load_cases():
        key = case["id"]
        audit(case)
        logs = [(ROOT / case[name]).read_text(encoding="utf8") for name in ("log", "faultLog")]
        for fault, log in enumerate(logs):
            rows = check(key, bool(fault), log)
            first = next(r for r in rows if r.startswith("TLM_READ "))
            changes = [
                ("EXIT 0", "EXIT 2"), ("-sv_seed 1", "-sv_seed 3"),
                ("Built simulation snapshot tlm_lab", "Snapshot missing"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("TLM_BEGIN ns=0", "TLM_BEGIN ns=1"),
                ("TLM_OFFER ns=5", "TLM_OFFER ns=6"), ("data=3c", "data=ff"),
                (first + "\n", ""), (first + "\n", (first + "\n") * 2),
                (first, first.replace("used=", "used=9")),
                (rows[-1], rows[-1] + "\n" + rows[-1]),
                ("taken=", "taken=9"), ("pending=", "pending=9"),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"),
                ("UVM_WARNING :    0", "UVM_WARNING :    1"),
                ("UVM-1.2", "UVM-unknown"),
                ("UVM_ERROR :", "UVM_ERROR fixture.sv(1) [CUSTOM] unplanned\nUVM_ERROR :")
            ]
            if fault:
                changes += [("[TLM_CHECK] wrong", "[OTHER_CHECK] wrong"), ("[TLM_CHECK]     1", "[TLM_CHECK]     0")]
            if key == "tlm-peek":
                changes += [("api=peek" if fault else "api=get", "api=get" if fault else "api=peek"),
                            ("size=2", "size=1")]
            elif key == "tlm-snapshot":
                changes += [("shared=", "shared=0"), ("used=0 same="+str(fault), "used=0 same="+str(1-fault))]
            else:
                changes += [("data=3c ok=0", "data=3c ok=1"), ("TLM_RETRY ns=21", "TLM_RETRY ns=22"),
                            ("data=--" if fault else "api=try_get ok=1", "data=3c" if fault else "api=try_get ok=0")]
            for old, new in changes:
                altered = log.replace(old, new, 1)
                require(log != altered, "Missing test target: " + old)
                reject(lambda: check(key, bool(fault), altered), old)
                count += 1
        reject(lambda: pair(case, logs[::-1]), "swapped normal and fault")
        identity = "Using 4 slave threads."
        changed = logs[1].replace(identity, identity + "\nBuild B")
        require(logs[1] != changed, "Missing build identity")
        reject(lambda: pair(case, [logs[0], changed]), "mixed builds")
        count += 2
    print(f"PASS tlmlab evidence: 6 originals accepted, {count} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    tests()
