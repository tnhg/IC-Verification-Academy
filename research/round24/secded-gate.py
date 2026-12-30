"""Exercise the SECDED evidence validators on altered in-memory copies, below evidence.json."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent
lab=next(p for p in (base/"secded",base.parents[1]/"labs/secded") if (p/"checks.py").exists())
sys.path.insert(0,str(lab))
from checks import VERDICTS,sources,synthesis,sweep,validate
logs=lab/"logs"
sources()
count=0


def reject(name,call,reason):
    global count
    try:
        call()
    except ValueError as exc:
        assert reason in str(exc),str(exc)
        print("REJECT",name,"|",str(exc).split(":")[0])
        count+=1
    else:
        raise AssertionError(name)


def body(fault):
    data=(logs/("secded.fault.log" if fault else "secded.log")).read_text("utf8")
    verdict=VERDICTS[int(fault)]+"\n"
    assert data.endswith(verdict)
    return data[:-len(verdict)]


for fault in [False,True]:
    assert validate(logs,body(fault),fault)==VERDICTS[int(fault)]
print("BASELINE full upstream + sweep + synthesis + both timelines verified")
for fault,before,after,name in [
    (False,"-g2012","-g2005","wrong-language"),
    (False,"warning: Some design elements","warning: Other design elements","unexpected-warning"),
    (False,"PASS: SECDED clean","FAIL: SECDED clean","upstream-failure"),
    (False,"rows=12496","rows=12495","missing-row-count"),
    (False,"disabled=12496","disabled=12495","disabled-control-count"),
    (False,"reverse_reads=16","reverse_reads=15","reverse-read-count"),
    (False,"ns=146 ","ns=147 ","wrong-sample-time"),
    (False,"2ca5a51235","2ca5a51234","premature-writeback"),
    (False,"ns=166 op=reset","ns=166 op=idle","missing-reset"),
    (False,"tick=6 ns=76 op=flip","tick=6 ns=76 op=read","wrong-operation"),
    (True,"corrected=0 fatal=0","corrected=1 fatal=0","upstream-status"),
    (True,"EXIT 2","EXIT 0","swallowed-make-error"),
    (True,"got=0 expected=1","got=1 expected=1","false-flag-defect"),
    (True,"EXIT 1","EXIT 0","swallowed-vvp-error"),
    (True,"EXIT 1","EXIT 1\nTRACE tick=14","unearned-continuation")
]:
    raw=body(fault)
    assert before in raw
    changed=raw.replace(before,after,1)
    reject(name,lambda:validate(logs,changed,fault),"Extra or missing" if name=="unearned-continuation" else "Unexpected transcript")
for path,fn,before,after,name,reason in [
    ("sweep",sweep,b"6ca5a51234",b"2ca5a51234","wrong-storage","Sweep line"),
    ("sweep",sweep,b"1 1 0\n",b"1 0 0\n","lost-correction","Sweep line"),
    ("sweep",sweep,b"1 0 1\n",b"1 1 0\n","double-as-single","Sweep line"),
    ("sweep",sweep,b"0 0000000002 ",b"0 0000000001 ","repeated-mask","Sweep line"),
    ("sweep",sweep,b"valid corr unc\n",b"valid corr unc ","no-header","Sweep size"),
    ("synthesis",synthesis,b"Warning: Replacing",b"Warning: Replaced","changed-warning","Unexpected synthesis warning"),
    ("synthesis",synthesis,b"reported 0 problems",b"reported 1 problems","failed-check","Synthesis checks"),
    ("synthesis",synthesis,b"3537\n",b"3538\n","wrong-cell-count","Cell count"),
    ("synthesis",synthesis,b"624\n",b"623\n","wrong-register-count","Cell distribution"),
    ("synthesis",synthesis,b"Printing statistics",b"Skipping statistics","wrong-pass","Unexpected Yosys report")
]:
    raw=(logs/(path+".log")).read_bytes()
    assert before in raw
    changed=raw.replace(before,after)
    reject(name,lambda:fn(changed),reason)
assert count==25
print("PASS secded gate",count,"deliberate defects rejected below manifest layer")
