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
                ("Built simulation snapshot field_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("FLD_BEGIN ns=0", "FLD_BEGIN ns=5"), ("copied=5a", "copied=00"),
                ("bits=8", "bits=0"), ("stamp=22", "stamp=11"),
                ("FLD_VIEW ns=3 n=3", "FLD_VIEW ns=3 n=4"),
                ("FLD_INPUT ns=1", "FLD_INPUT ns=0"),
                ("value: 'ha5", "value: 'h00"), ("stream=101", "stream=110"),
                ("want=1", "want=0"), ("got=1", "got=0"),
                ("mismatches=", "mismatches=9"), ("end_ns=", "end_ns=9"),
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
                gap = "\n\n" if a.startswith("FLD_PRINT ") else "\n"
                changes.append((a+gap+b, b+gap+a))
            if fault:
                changes += [("[FLD_CHECK] field policy disagrees", "[FLD_CHECK] spurious"),
                            ("[FLD_CHECK]     1", "[FLD_CHECK]     0"),
                            ("bad=1", "bad=0")]
            if key == "fld-compare" and fault:
                changes += [("equal=1 text_equal=0", "equal=0 text_equal=0")]
            if key == "fld-print" and fault:
                changes += [("equal=0 text_equal=1", "equal=0 text_equal=0")]
            if key == "fld-pack" and fault:
                changes += [("bits=20", "bits=12"), ("stream=10101010010100100010", "stream=10101010010100010001")]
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
    print(f"PASS fieldlab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
