"""Check that the offline oracle rejects damaged traces, even without hash checks."""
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
            pin = next(x for x in rows if x.startswith("RND_PIN "))
            drive = next(x for x in rows if x.startswith("RND_DRIVE "))
            replacements = [
                ("EXIT 0", "EXIT 2"),
                ("-sv_seed 1", "-sv_seed 2"),
                ("Built simulation snapshot rnd_lab", "Snapshot missing"),
                ("RND_BEGIN ns=0", "RND_BEGIN ns=1"),
                (rows[2] + "\n", ""),
                (rows[-1], rows[-1] + "\n" + rows[-1]),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"),
                (pin, pin.replace("ns=5", "ns=6")),
                (pin, pin.replace("n=1", "n=2")),
                (drive, drive.replace("data=", "data=0")),
                (drive, drive.replace("ready=", "ready=0")),
                ("RND_DONE ns=10\n", ""),
            ]
            if fault:
                replacements.append(("[RND_CHECK] expected", "[WRONG_CHECK] expected"))
            if key == "rnd-guard":
                replacements += [("ok=0 data=", "ok=1 data="),
                                 ("RND_RETURN ns=11", "RND_POST ns=11 data=55 ready=1\nRND_RETURN ns=11")]
                if fault:
                    replacements.append(("ns=15 data=dc", "ns=15 data=34"))
                else:
                    replacements.append(("RND_BLOCK ns=11", "RND_GRANT ns=11"))
            if key == "rnd-macro" and fault:
                replacements += [("[RNDFLD] Randomization", "[OTHER] Randomization"),
                                 ("UVM_WARNING :    1", "UVM_WARNING :    0"),
                                 ("RND_PIN ns=5 data=2a", "RND_PIN ns=5 data=3c")]
            if key == "rnd-hook" and fault:
                replacements.append(("before=52 after=53", "before=52 after=52"))
            for old, new in replacements:
                altered = log.replace(old, new, 1)
                require(log != altered, "Missing test target: " + old)
                reject(lambda: check(key, bool(fault), altered), old)
                count += 1
        reject(lambda: pair(case, logs[::-1]), "swapped normal and fault")
        count += 1
    print(f"PASS randomlab evidence: 6 originals accepted, {count} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    tests()
