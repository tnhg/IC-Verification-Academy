"""Faults in historical input, monitor timing, per-direction result and evidence files."""
from audit import BASE, UVM, audit, check, expected, need, verify_basic


def reject(call, hint):
    try:
        call()
    except ValueError:
        return 1
    raise AssertionError("Accepted corrupted IRQ evidence: "+hint)


def main():
    audit()
    total = 0
    for fault,name in enumerate(("normal","fault")):
        body = (BASE/"logs"/(name+".log")).read_text(encoding="utf8")
        total += reject(lambda:check(not fault,body),"wrong variant")
        changes = [("EXIT 0","EXIT 1"),("SOURCE TB/irq/irq_pkg.svh","SOURCE TB/irq/other.svh"),
                   ("SOURCE probe.sv SHA256","SOURCE probe.sv SHA256 0"),("-sv_seed 1","-sv_seed 3"),
                   ("Time Resolution for simulation is 1ps","Time Resolution for simulation is 1ns"),
                   ("irq_pkg","missing_pkg"),("Running test irq_probe","Running test other"),
                   ("UVM_ERROR :","UVM_ERROR @ 0 [OTHER] X\nUVM_ERROR :"),
                   ("UVM_FATAL :    0","UVM_FATAL :    1"),("UVM_WARNING :    0","UVM_WARNING :    1"),
                   ("UVM-1.2","UVM-2020"),("[RNTST]     1","[RNTST]     2"),
                   ("$finish called at time : 33 ps","$finish called at time : 33 ns"),
                   ("UVM_INFO :","ERROR: failed\nUVM_INFO :"),
                   ("rise=31 fall=32","rise=31 fall=31"),("actual_ps=11999999","actual_ps=12000"),
                   ("actual_ps=12000001","actual_ps=12000"),("actual_ps=8000001","actual_ps=8000"),
                   ("actual_ps=7999999","actual_ps=8000"),("actual_ps=11500000","actual_ps=11500"),
                   ("f_count=1","f_count=0"),("r_count=1","r_count=0"),
                   ("pred_tol=1000000","pred_tol=2000000"),("actual_ps=179805000","actual_ps=179805001")]
        if fault:
            changes += [("line=40","line=43"),("bad=1","bad=0"),("probe.sv(98)","probe.sv(99)"),
                        ("[IRQ_BOUND]     1","[IRQ_BOUND]     0"),("mismatches=2","mismatches=1")]
        records = expected(fault)
        for line in records:
            changes += [(line+"\n",""),(line+"\n",(line+"\n")*2)]
            for token in line.split()[1:]:
                changes.append((line,line.replace(token,token+"1",1)))
        for a,b in zip(records,records[1:-1]):
            changes.append((a+"\n"+b,b+"\n"+a))
        for old,new in changes:
            need(old in body,"No test target: "+old)
            total += reject(lambda:check(fault,body.replace(old,new,1)),old)
    basic = (UVM/"logs/spi.log").read_text(encoding="utf8")
    for marker in ("Running test basic_test...","time_val=           156751000","time_val=           156785000",
                   "time_val=           179805000","time_val=           181785000","*** TEST PASSED, vectors: 2, pass: 2"):
        need(marker in basic,"No project record: "+marker)
        total += reject(lambda:verify_basic(basic.replace(marker,marker+"0",1)),marker)
    print(f"PASS IRQ evidence: 2 originals and 4 project timestamps verified, {total} corruptions rejected")


if __name__=="__main__":
    main()
