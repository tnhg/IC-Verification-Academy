"""Negative tests against the checker. No transcript is changed on disk."""
from audit import ROOT, audit, check, load_cases, pair, require


def reject(fn, why):
    try:
        fn()
    except ValueError:
        return
    raise ValueError("Invalid factory evidence accepted: " + why)


def tests():
    count = 0
    for case in load_cases():
        key = case["id"]
        audit(case)
        logs = [(ROOT / case[name]).read_text(encoding="utf8") for name in ("log", "faultLog")]
        for fault, log in enumerate(logs):
            rows = check(key, bool(fault), log)
            left = next(r for r in rows if "path=uvm_test_top.env_h.left " in r)
            right = next(r for r in rows if "path=uvm_test_top.env_h.right " in r)
            call = next(r for r in rows if "site=left" in r)
            changes = [
                ("EXIT 0", "EXIT 2"), ("-sv_seed 1", "-sv_seed 3"),
                ("Built simulation snapshot fac_lab", "Snapshot missing"),
                ("SOURCE src/fixture.sv SHA256 ", "SOURCE src/fixture.sv SHA256 0"),
                ("-testplusarg CASE="+key, "-testplusarg CASE=wrong"),
                ("FAC_BEGIN ns=0", "FAC_BEGIN ns=1"), ("requested=and_tester", "requested=mul_tester"),
                ("kind=type target=add_tester", "kind=type target=and_tester"),
                (left+"\n", ""), (right+"\n", (right+"\n")*2),
                (left, left.replace("via=factory", "via=new") if "via=factory" in left else left.replace("via=new", "via=factory")),
                (left, left.replace("env_h.left", "env.left")), (left, left.replace("actual=", "actual=wrong_")),
                (left+"\n"+right, right+"\n"+left), (call, call.replace("ns=10", "ns=11")),
                (call, call.replace("b=3", "b=2")), (call, call.split("y=")[0]+"y=0"),
                (rows[-1], rows[-1]+"\n"+rows[-1]), ("end_ns=15", "end_ns=16"),
                ("[TEST_DONE] 'run'", "[TEST_STOP] 'run'"),
                ("UVM_FATAL :    0", "UVM_FATAL :    1"), ("UVM_WARNING :    0", "UVM_WARNING :    1"),
                ("UVM-1.2", "UVM-unknown"), ("[UVM/COMP/NAMECHECK] ", "[NAMECHECK] "),
                ("UVM_ERROR :", "UVM_ERROR fixture.sv(1) [CUSTOM] unplanned\nUVM_ERROR :")
            ]
            if fault:
                changes += [("[FAC_CHECK] unexpected", "[OTHER_CHECK] unexpected"), ("[FAC_CHECK]     1", "[FAC_CHECK]     0")]
            if key == "fac-type":
                changes.append((rows[1]+"\n"+rows[2], rows[2]+"\n"+rows[1]))
            elif key == "fac-path":
                changes.append(("rel=env.left" if fault else "rel=env_h.left", "rel=env_h.left" if fault else "rel=env.left"))
            else:
                changes += [(rows[2]+"\n"+rows[3], rows[3]+"\n"+rows[2]), ("rel=env_h.*", "rel=env_h.right")]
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
    print(f"PASS factorylab evidence: 6 originals accepted, {count} damaged transcripts/pairings rejected")


if __name__ == "__main__":
    tests()
