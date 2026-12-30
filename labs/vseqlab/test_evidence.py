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
                ("Built simulation snapshot vsq_lab", "Missing snapshot"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("VSQ_BEGIN ns=31", "VSQ_BEGIN ns=32"),
                ("VSQ_VISIBLE ns=104", "VSQ_VISIBLE ns=88"),
                ("VSQ_DONE ns=45", "VSQ_DONE ns=55"),
                ("VSQ_WRITE ns=55", "VSQ_WRITE ns=45"),
                ("VSQ_READ ns=152", "VSQ_READ ns=136"),
                ("data=a1", "data=00"), ("full=0", "full=1"),
                ("ignored=", "ignored=9"), ("pending=0", "pending=1"), ("end_ns=", "end_ns=9"),
                ("SOURCE async/tb/uvm/fifo_pkg.sv SHA256", "SOURCE async/tb/uvm/replacement.sv SHA256"),
                ("PROJECT async ", "PROJECT async deadbeef"),
                ("SOURCE async/rtl/async_fifo.sv SHA256 ", "SOURCE async/rtl/async_fifo.sv SHA256 0"),
                ("Compiling package work.fifo_pkg", "Compiling package work.bad_pkg"),
                ("Compiling module work.async_fifo_default", "Compiling module work.empty"),
                ("[SB] matches=1", "[SB] matches=0"), ("reads accepted=1","reads accepted=0"),
                ("writes accepted=1", "writes accepted=0"), ("x_inc_empty=", "x_inc_empty=9"),
                ("[WRMON]     2","[WRMON]     1"), ("[RDMON]     2","[RDMON]     1"),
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
                changes += [("[VSQ_CHECK] incorrect coordination", "[VSQ_CHECK] spurious"),
                            ("[VSQ_CHECK]     1", "[VSQ_CHECK]     0"),
                            ("bad=1", "bad=0")]
            if key == "vsq-ready" and fault:
                changes += [("empty=1 accepted=0", "empty=0 accepted=1"), ("data=--", "data=a1"),
                            ("VSQ_RULE ns=89", "VSQ_RULE ns=153"), ("ignored(empty)=1","ignored(empty)=0")]
            if key == "vsq-join" and fault:
                changes += [("VSQ_RULE ns=45", "VSQ_RULE ns=136"),("r_finished=0","r_finished=1")]
            if key == "vsq-stop":
                changes += [("r_stopped=1","r_stopped=0"), ("VSQ_KILL ns=62","VSQ_KILL ns=61"),
                            ("child=recovery","child=reader")]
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
    print(f"PASS vseqlab evidence: 6 originals accepted, {n} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    main()
