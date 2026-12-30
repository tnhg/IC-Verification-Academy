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
                ("Built simulation snapshot pck_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("PCK_BEGIN ns=6", "PCK_BEGIN ns=5"),
                ("write=1", "write=0"), ("bits=12", "bits=16"),
                ("PCK_PIN ns=15", "PCK_PIN ns=16"),
                ("PCK_PIN ns=125", "PCK_PIN ns=120"),
                ("used=12", "used=11"), ("first_bad=", "first_bad=9"),
                ("wire_bad=", "wire_bad=9"), ("decoded_bad=", "decoded_bad=9"), ("end_ns=", "end_ns=9"),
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
                changes += [("[PACK_CHECK] frame contract", "[PACK_CHECK] spurious"),
                            ("[PACK_CHECK]     1", "[PACK_CHECK]     0"),
                            ("bad=1", "bad=0")]
            if key == "pck-align" and fault:
                changes += [("edge=13 got=0 want=-1", "edge=13 got=0 want=0"),
                            ("count=16 first=001 last=010", "count=16 first=001 last=001"),
                            ("clocks=16", "clocks=12")]
            if key == "pck-order" and fault:
                changes += [("raw=669", "raw=396"), ("mismatch=2", "mismatch=0"),
                            ("addr=3 data=96 bad=0", "addr=6 data=69 bad=0")]
            if key == "pck-swap" and fault:
                changes += [("swap=1", "swap=0"), ("addr=7 data=54 bad=1","addr=2 data=a7 bad=0")]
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
    print(f"PASS packlab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
