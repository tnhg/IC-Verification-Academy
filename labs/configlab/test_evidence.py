"""Exercise the transcript checker independently of the archive hashes."""
from audit import ROOT, audit, check, expected, load_cases, pair, require


def reject(fn, why):
    try:
        fn()
    except ValueError:
        return
    raise ValueError(f"Invalid evidence accepted: {why}")


def tests():
    count = 0
    for case in load_cases():
        key = case["id"]
        audit(case)
        logs = [(ROOT / case[name]).read_text(encoding="utf8") for name in ("log", "faultLog")]
        for fault, log in enumerate(logs):
            rows = expected(key, fault)
            replacements = [
                ("EXIT 0", "EXIT 3"),
                ("-sv_seed 1", "-sv_seed 3"),
                ("Built simulation snapshot cfg_lab", "Snapshot missing"),
                ("CFG_BEGIN ns=0", "CFG_BEGIN ns=1"),
                (rows[2] + "\n", ""),
                (rows[-1], rows[-1] + "\n" + rows[-1]),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"),
            ]
            if fault:
                replacements += [("[CFG_CHECK] expected", "[WRONG_CHECK] expected")]
            else:
                pin = next(row for row in rows if row.startswith("CFG_PIN "))
                replacements += [(pin, pin.replace("ns=5", "ns=6")), (pin, pin.replace("hits=1", "hits=2"))]
            for old, new in replacements:
                broken = log.replace(old, new, 1)
                require(broken != log, "Missing test target: " + old)
                reject(lambda: check(key, fault, broken), old)
                count += 1
        reject(lambda: pair(case, logs[::-1]), "swapped runs")
        count += 1
    print(f"PASS configlab evidence: 8 originals accepted, {count} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    tests()
