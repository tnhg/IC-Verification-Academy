"""Negative tests for semantic gates; skip manifest hashes so the parser itself must reject."""
import shutil
from pathlib import Path
import tempfile
from setup_tools import ROOT,check
from checks import validate,VERDICTS
import matrix
import units

archive=ROOT/"logs"
def raw(name):return (archive/name).read_text("utf8")

def reject(fn,*args):
    try:fn(*args)
    except (ValueError,KeyError):return
    raise AssertionError(fn.__name__+" unexpectedly accepted corruption")

def bad(data,a,b):
    check(a in data,"fixture text absent "+a)
    return data.replace(a,b,1)

def test():
    trials=0
    for fault,name in enumerate(("apbi2s.log","apbi2s.fault.log")):
        text=raw(name).removesuffix(VERDICTS[fault]+"\n") if hasattr(str,"removesuffix") else raw(name)[:-len(VERDICTS[fault])-1]
        validate(text,bool(fault))
        for a,b in (("step=20 tick=1065","step=20 tick=1064"),("irq_pre=0","irq_pre=1"),
                    ("left=8001","left=8000"),("word=7e811234","word=7e811235"),
                    ("samples=193","samples=192"),("FORMAT 0x02","FORMAT 0x03"),
                    ("COVERAGE HIT: w1c_event_race","COVERAGE HIT: other"),
                    ("SIMULATION PASSED","SIMULATION FAILED"),("EXIT 0","EXIT 1")):
            reject(validate,bad(text,a,b),bool(fault));trials+=1
        reject(validate,text+"SIMULATION PASSED\n",bool(fault));trials+=1
        reject(validate,text,not fault);trials+=1
    replay=raw("time-replay.log")
    for a,b in (("real_ns=1000.0","real_ns=1001.0"),("fmt_t=1000","fmt_t=1001"),
                ("addr=00400000","addr=00400001"),("1000 ns","10000 ns"),
                ("-seed -1530485497","-seed 1"),("SIMULATION PASSED","SIMULATION FAILED")):
        reject(units.compare,bad(replay,a,b));trials+=1
    with tempfile.TemporaryDirectory(dir=ROOT) as wd:
        p=Path(wd)
        for n in ("regression.log","sweep.log","sweep-pairs.log","coverage.log","waiver-lint.log","time-map.tsv"):
            shutil.copyfile(archive/n,p/n)
        for n,a,b,fn,extra in (
                ("regression.log","SIMULATION PASSED","SIMULATION SKIPPED",matrix.functionals,(False,)),
                ("sweep.log","48/48","47/48",matrix.functionals,(True,)),
                ("sweep-pairs.log","no transmit path","no receive path",matrix.functionals,(True,)),
                ("sweep-pairs.log","6 frames from frame","4 frames from frame",matrix.functionals,(True,)),
                ("coverage.log","default__tx_formats","default__rx_formats",matrix.coverage,()),
                ("waiver-lint.log","EXIT 0","EXIT 1",matrix.coverage,())):
            (p/n).write_text(bad(raw(n),a,b),encoding="utf8")
            reject(fn,p,*extra);trials+=1
            shutil.copyfile(archive/n,p/n)
        (p/"time-map.tsv").write_text(bad(raw("time-map.tsv"),"10000\t1000","10000\t10000"),encoding="utf8")
        reject(units.compare,replay,None,p);trials+=1
    print("OK apbi2s",trials,"semantic corruption checks")
if __name__=="__main__":
    test()
