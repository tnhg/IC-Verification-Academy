"""Check rejection of forged or incomplete evidence without relying on archive SHA-256."""
from copy import deepcopy
import json
from audit import ROOT,LOGS,check,sources,edits,verify_ci,verify_trials,verify_mutants,verify_short,audit


def test_evidence():
    audit()
    logs={n:(ROOT/"logs"/n).read_text("utf8") for n in LOGS}
    trials=json.loads(logs["trials.json"])
    mutants=json.loads(logs["mutants.json"])
    ids=[r["id"] for r in mutants]
    reference=list(edits(sources()))
    totals={k:sum(r[k] for r in trials) for k in trials[0]}
    n=0

    def reject(func,*args):
        nonlocal n
        try:func(*args)
        except ValueError:
            n+=1
        else:raise AssertionError("Accepted bad evidence: "+func.__name__)

    for name in ("apbsram.log","apbsram.fault.log"):
        rows=logs[name].splitlines(keepends=True)
        for i,row in enumerate(rows):
            if not row.startswith(("SRAM ","FAIL: ","EXIT ","FATAL: ","RESULT: ","RDATA_MISMATCH","$ ")):continue
            for change in ([],[row,row]):
                reject(verify_short,{**logs,name:"".join(rows[:i]+change+rows[i+1:])},mutants[-1])
    for name,a,b in [
        ("apbsram.log","tick=2 ","tick=3 "),("apbsram.log","errors\nALL TESTS PASSED","errors\nTESTS FAILED"),
        ("apbsram.log","pslverr=287","pslverr=0"),("apbsram.log","reset_busy=4","reset_busy=0"),
        ("apbsram.log","cell=xxxxxxxx","cell=00000000"),("apbsram.log","checks=17109","checks=17100"),
        ("apbsram.log","seed=1","seed=2"),("apbsram.log","EXIT 0","EXIT 1"),
        ("apbsram.fault.log","cell=deadbeef","cell=12345678"),("apbsram.fault.log","read=2","read=1"),
        ("apbsram.fault.log","EXIT 1","EXIT 0"),("apbsram.fault.log","58 errors","0 errors"),
        ("apbsram.fault.log","DETECTED apbsram","PASS apbsram"),("apbsram.fault.log","7c3de2","8c3de2")
    ]:
        check(a in logs[name],"Missing sample "+a)
        reject(verify_short,{**logs,name:logs[name].replace(a,b,1)},mutants[-1])
    for name in ("mut-directed.log","mut-random.log","default.log","random.log","directed.log"):
        reject(verify_ci,{**logs,name:logs[name].replace("EXIT 0","EXIT 1")},ids,totals)
    reject(verify_ci,{**logs,"random.log":logs["random.log"].replace("200 of 200","199 of 200")},ids,totals)
    reject(verify_ci,{**logs,"mut-random.log":logs["mut-random.log"].replace("caught:","SURVIVED:",1)},ids,totals)
    for k in trials[0]:
        changed=deepcopy(trials)
        changed[0][k]+=1
        reject(verify_trials,changed)
    forged=deepcopy(trials)
    forged[0]["ops"]+=1
    forged[0]["start_ok"]+=1
    reject(verify_trials,forged)
    reject(verify_trials,trials[:-1])
    for i,mutant in enumerate(mutants):
        for k,bad in [("id","invalid"),("lines",[]),("sha256","0"*64),("file","bogus")]:
            broken=deepcopy(mutants)
            broken[i][k]=bad
            reject(verify_mutants,broken,reference)
        for mode in ("directed","random"):
            for k,bad in [("seed",2),("first","COMPILE ERROR"),("first","FAIL: PRDATA: got 00000000 expected 00000000 (t=123000)"),("result","TIMEOUT")]:
                broken=deepcopy(mutants)
                broken[i][mode][k]=bad
                reject(verify_mutants,broken,reference)
    print(f"PASS apbsram | {n} corrupted samples rejected")


if __name__=="__main__":
    test_evidence()
