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
                ("Built simulation snapshot byt_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("BYT_BEGIN ns=6", "BYT_BEGIN ns=5"),
                ("q=a63c", "q=0000"), ("whole=", "whole=9"), ("toggle=", "toggle=9"),
                ("BYT_PIN ns=15", "BYT_PIN ns=16"),
                ("old=a63c", "old=a65c"),
                ("BYT_PRED ns=15 n=1", "BYT_PRED ns=15 n=3"),
                ("BYT_CHECK ns=16", "BYT_CHECK ns=15"),
                ("reports=", "reports=9"), ("errors=", "errors=9"), ("end_ns=", "end_ns=9"),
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
                changes += [("[BYTE_CHECK] prediction", "[BYTE_CHECK] spurious"),
                            ("[BYTE_CHECK]     1", "[BYTE_CHECK]     0"),
                            ("bad=1", "bad=0")]
            if key == "byt-field" and fault:
                changes += [("q=a652 mirror=d452", "q=a652 mirror=a652"),
                            ("q=7b52 mirror=d452", "q=7b52 mirror=7b52"),
                            ("errors=2", "errors=0")]
            if key == "byt-repeat" and fault:
                changes += [("n=2 data=1342 mirror=a642", "n=2 data=1342 mirror=b542"),
                            ("predictions=2", "predictions=1")]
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
    print(f"PASS bytelab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
