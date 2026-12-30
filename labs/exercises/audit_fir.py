"""Reconstruct both FIR predictions offline. Inject corruption in memory only."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("prediction_runner",ROOT/"run.py")
suite=importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)


def negative(entry,log,old,new):
    suite.require(log.count(old)==1,"Non-unique mutation anchor "+old)
    try:
        suite.check(entry,log.replace(old,new))
    except ValueError:
        return
    raise RuntimeError("Accepted altered record "+entry["id"]+" "+old)


def audit():
    entries=json.loads((ROOT/"index.json").read_bytes())
    count=0
    for name in ("fir-floor","fir-rails"):
        entry,=[e for e in entries if e["id"]==name]
        for path,key in (("file","sourceSha"),("log","logSha")):
            expected=entry[key]
            data=(ROOT/entry[path]).read_bytes()
            suite.require(sha256(data).hexdigest()==expected,"SHA-256 "+entry[path])
        log=(ROOT/entry["log"]).read_text("utf8")
        suite.check(entry,log)
        suite.require(entry["lesson"]=="sv-"+name and len(entry["options"])==3,"Lesson pairing")
        floor=name=="fir-floor"
        choice=[int(v.replace("−","-")) for v in re.findall(r"[−-]?\d+",entry["options"][entry["answer"]])]
        wanted=[int(t.partition("=")[-1])for t in entry["result"].split()[2:]]
        suite.require(choice==wanted,"Selected answer")
        row=next(x for x in log.splitlines()if x.startswith("POINT " if floor else "GAIN "))
        changes=[
            ("SHA256 ","INPUT "),("DUT https://","DUT old://"),("\nRTL ","\nUNVERIFIED "),
            ("analyzing module experiment","analyzing module altered"),
            ("Compiling module work.experiment","Compiling module work.altered"),
            ("Built simulation snapshot sim",""),("xsim v2023.2","xsim v2024.2"),
            ("Time resolution is 1 ps","Time resolution is 1 ns"),
            ("run -all\n","run -all\nWARNING: changed\n"),
            (row+"\n",""),(row+"\n",(row+"\n")*2),
            (entry["result"],entry["result"]+"0"),
            ("$finish called at time : ","$finish called at time : 0"),
            ("Exiting xsim at","Interrupted xsim at"),
        ]
        if floor:
            changes.extend([
                ("Compiling module work.fir_math(OPT=1)","Compiling module work.fir_math_default"),
                ("taps=-1,-1,-1,-2","taps=-1,-1,-1,-1"),
                ("w=-9 shift=-2 div=-1 misses","w=-9 shift=-1 div=-1 misses"),
                ("raw=-36864 shift=-2 div=-1","raw=-36864 shift=-1 div=-1"),
                ("BIN r=0 neg=32768","BIN r=0 neg=32767"),
                ("weights=524281","weights=524280"),
                ("sum_y=-491513","sum_y=491513")])
        else:
            changes.extend([
                ("Compiling module work.fir4_pipeline","Compiling module work.fir4"),
                ("STAGE ns=655366","STAGE ns=655365"),
                ("a=-32770 b=-32770","a=32766 b=32766"),
                ("GAIN ns=655385","GAIN ns=655375"),
                ("raw=-536903680 wide=-32770 late=32766","raw=-536903680 wide=-32770 late=-32768"),
                ("dc=65536 low=16384","dc=65536 low=16383"),
                ("sum_y=-278525","sum_y=-278524")])
        for old,new in changes:
            negative(entry,log,old,new)
        count+=len(changes)
        print("OK",name,"| original RTL, source, measurements and answer | rejected",len(changes),"corruptions")
    return "PASS FIR predictions | 2 XSim archives | 524281 weights + 262144 transfers | "+str(count)+" negative checks"


if __name__=="__main__":
    print(audit())
