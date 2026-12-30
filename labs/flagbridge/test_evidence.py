"""Mutation tests use verify() without the archived hashes, so each substantive check must work."""
import tempfile
import shutil
from pathlib import Path
from audit import BASE, MODES, audit, verify, check

def run():
    audit()
    folder=BASE/"logs"
    with tempfile.TemporaryDirectory(prefix="flag-audit-") as name:
        tmp=Path(name)
        for f in folder.glob("*.log"):
            shutil.copyfile(f,tmp/f.name)
        count=0
        def reject(mode,mistake,before,after,lint=False):
            nonlocal count
            p=tmp/(mode+("-lint" if lint else "")+".log")
            old=p.read_bytes()
            check(before.encode() in old, "Missing mutation anchor "+mistake)
            p.write_bytes(old.replace(before.encode(),after.encode(),1))
            try:
                verify(tmp,mode)
            except ValueError:
                count+=1
            else:
                raise AssertionError(mode+" accepted "+mistake)
            finally:
                p.write_bytes(old)

        for mode in MODES:
            for mistake,old,new in (
                ("source","SOURCE flags.svh ","SOURCE fake.svh "),
                ("stale suite","SIM fld-pack fault","SIM fld-print normal"),
                ("wrong version","FB_BASE version=","FB_BASE version=stale-"),
                ("flag spelling","kind=explicit_stamp","kind=legacy_stamp"),
                ("false equality","start=cc equal=1","start=cc equal=0"),
                ("bad destination","kind=explicit_stamp source=5a start=cc equal=1 copied=5a",
                                   "kind=explicit_stamp source=5a start=cc equal=1 copied=cc"),
                ("wrong stream","delta=8","delta=4"),
                ("missing IRQ","FB_IRQ kind=irq_item","SKIP kind=irq_item"),
                ("false transfer","asserted=1 after=1","asserted=0 after=1"),
                ("wrong tolerance","tol=2000000","tol=1999999"),
                ("wrong start","start=1 before=0","start=2 before=0"),
                ("wrong case","FLD_BEGIN ns=0 case=fld-compare","FLD_BEGIN ns=1 case=fld-print"),
                ("wrong data","edit=address write=1 addr=5","edit=address write=1 addr=2"),
                ("extra record","FLD_INPUT ns=1","FB_FLAG stale\nFLD_INPUT ns=1"),
                ("broken print","text=tx: { write:","text=tx: { bogus:"),
                ("bit alignment","stream=","stream=1"),
                ("missing error","UVM_ERROR bridge.sv(159)","UVM_INFO bridge.sv(159)"),
                ("wrong ID","[FLD_CHECK] field","[SETUP] field"),
                ("false positive","mismatches=0 first=0","mismatches=1 first=3"),
                ("bad first","mismatches=1 first=2","mismatches=1 first=3"),
                ("false summary","UVM_ERROR :    1","UVM_ERROR :    0"),
                ("fatal","UVM_FATAL :    0","UVM_FATAL :    1"),
                ("dirty exit","EXIT 0\nSIM fld-print fault","EXIT 2\nSIM fld-print fault"),
                ("early finish","end_ns=5","end_ns=4"),
            ):
                reject(mode,mistake,old,new)
            if mode!="x12":
                reject(mode,"warning count","[UVM/FIELDS/NO_FLAG]     2","[UVM/FIELDS/NO_FLAG]     1")
                reject(mode,"warning site","irq_item.sv(12)","irq_item.sv(11)")
                reject(mode,"tool ID","Verilator 5.052","Verilator 5.000")
                reject(mode,"command","+CASE=fld-pack +FAULT","+CASE=fld-pack")
            if mode in ("a31","v32"):
                reject(mode,"original failure location","fixture.sv:103:14:","fixture.sv:200:14:",True)
                reject(mode,"original failure status","EXIT 1","EXIT 0",True)
                reject(mode,"stale but tolerated","before=1 copied=1 asserted=1 after=1","before=1 copied=2000001 asserted=1 after=1")
                reject(mode,"out of tolerance","before=0 copied=1 asserted=1 after=0","before=0 copied=1 asserted=1 after=1")
        reject("a31-legacy","compile switch"," -DUVM_LEGACY_FIELD_MACRO_SEMANTICS "," ")
        reject("a31-readme","misleading alias"," -DUVM_LEGACY_FIELD_SEMANTICS "," -DUVM_LEGACY_FIELD_MACRO_SEMANTICS ")
        reject("x12","seed","-sv_seed 1","-sv_seed 0")
        reject("v32","fork substitution","UVM_HOME lib 1eab","UVM_HOME lib 78c0")
        audit(tmp)
    print("PASS flagbridge: rejected",count,"mutations independently of archived log hashes.")


if __name__=="__main__":
    run()
