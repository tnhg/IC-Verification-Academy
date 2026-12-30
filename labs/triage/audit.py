"""Audit archived regressions and independent first-difference expectations. No simulator needed."""
from pathlib import Path
import hashlib
import re

ROOT = Path(__file__).resolve().parent
TRIALS = {f"count-{x}":i for i,x in enumerate("abcde",1)}
FIXED = {"fix-counter-b":2,"fix-counter-c":3,"fix-counter-d":4,
         "fix-monitor-d":4,"fix-enable-e":5}
ALL = ("gate-build","gate-fixed",*TRIALS,*FIXED)
# All trials use deterministic vectors. The second schedule delays the first stall by two clocks.
ORDINARY = ("00","11","10","10","11","01")
DELAYED = ("00","01","11","11","10","11")
FIRST = {"count-b":(2,1,2,"dut",4),"count-c":(4,2,3,"dut",2),
         "count-d":(2,1,2,"mon",4),"fix-counter-d":(2,1,2,"mon",4)}
ELAB = ("xelab","-timescale","1ns/1ps")
SIM = ("xsim","triage_demo","-sv_seed","1","-runall")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prepared(name):
    """Prepare a pristine copy, optionally changing exactly one site in memory."""
    if name.startswith("gate"):
        files = ["compile_attempt.sv"] + (["check_repair.sv"] if name=="gate-fixed" else [])
    else:
        files = ["count.sv"]
    text = {file:(ROOT/"src"/file).read_text(encoding="utf8") for file in files}
    edit = None
    if name=="gate-fixed":
        edit = ("valid && ;","valid && ready;")
    elif name.startswith("fix-counter-"):
        edit = ("mode ? valid : (valid && ready)) count","valid && ready) count")
    elif name=="fix-monitor-d":
        edit = ("mode ? valid : (valid && ready)) published","valid && ready) published")
    elif name=="fix-enable-e":
        edit = ("tick != 0 && trial != 5","tick != 0")
    if edit:
        target = files[0]
        require(text[target].count(edit[0])==1,"ambiguous repair site")
        text[target] = text[target].replace(*edit)
    return {f"src/{k}":v.encode("utf8") for k,v in text.items()}


def program(name):
    sources = prepared(name)
    trial = TRIALS.get(name,FIXED.get(name))
    top = "replay" if trial else "check_repair"
    args = f"-testplusarg TRIAL={trial}\n" if trial else ""
    commands = [("xvlog","-sv",*sources)]
    if name!="gate-build":
        commands += [(*ELAB,top,"-s","triage_demo"), SIM+(("-f","trial.args") if args else ())]
    header = "".join(f"SOURCE {file} SHA256 {hashlib.sha256(data).hexdigest()}\n"
                     for file,data in sources.items())
    return sources,commands,args,header


def events(name):
    """Recompute required TRACE, CHECK_FAIL and SUMMARY rows without reading the DUT."""
    trial = TRIALS.get(name,FIXED.get(name))
    expected,observed,reported,checks = 0,0,0,0
    failures = []
    rows = [f"PLAN trial={trial} planned=5"]
    for tick,pair in enumerate(DELAYED if trial==3 else ORDINARY):
        valid,ready = map(int,pair)
        accept = pair=="11"
        expected += accept
        observed += valid if name in ("count-b","count-c") else accept
        reported += valid if name in ("count-d","fix-counter-d") else accept
        rows.append(f"TRACE tick={tick} rst_n={int(tick!=0)} valid={valid} ready={ready} "
                    f"expected={expected} dut={observed} monitor={reported}")
        if not tick or name=="count-e":
            continue
        checks += 1
        if observed!=expected or reported!=expected:
            got,path = (observed,"dut") if observed!=expected else (reported,"mon")
            failures.append((tick,expected,got,path))
            rows.append(f"CHECK_FAIL tick={tick} expected={expected} got={got} path={path}")
    result = (*failures[0],len(failures)) if failures else None
    require(result==FIRST.get(name),f"{name} symptom changed")
    rows.append(f"SUMMARY planned=5 checks={checks} errors={len(failures)}")
    return rows


def check(name,text):
    require(name in ALL,"unknown trial")
    _,commands,args,header = program(name)
    require(text.startswith(header),f"{name} source digest changed")
    body = text.splitlines()
    require([x for x in body if x.startswith("$ ")]==["$ "+" ".join(c) for c in commands],
            f"{name} unexpected command sequence")
    exits = [l for l in body if l.startswith("EXIT ")]
    issues = [l for l in body if re.match(r"(?i)^(?:warning|critical warning|error|fatal):",l)]
    if name=="gate-build":
        require(exits==["EXIT 1"] and issues==[
            "ERROR: [VRFC 10-4982] syntax error near ';' [src/compile_attempt.sv:6]",
            "ERROR: [VRFC 10-8530] module 'compile_attempt' is ignored due to previous errors [src/compile_attempt.sv:2]"],
            f"{name} expected only the missing operand diagnosis and follow-up")
        require("run -all" not in body and "TRACE " not in text,f"{name} unexpectedly simulated")
        return
    require(exits==["EXIT 0"]*3 and not issues,f"{name} tool failure: {issues}")
    require(text.count("Built simulation snapshot triage_demo")==1 and body.count("run -all")==1,
            f"{name} snapshot or simulation missing")
    require(body[-1]=="EXIT 0" and text.count("$finish called")==1,f"{name} incomplete")
    if args:
        require("trial.args\n"+args+"$ xsim " in text,f"{name} bad argument file")
        target = events(name)
    else:
        target = [f"PROBE valid={v} ready={r} accepted={v*r}" for v in range(2) for r in range(2)]
        target.append("RECHECK samples=4")
    prefix = ("PLAN ","TRACE ","CHECK_FAIL ","SUMMARY ","PROBE ","RECHECK ")
    rows = [line for line in body if line.startswith(prefix)]
    start = body.index("run -all")+1
    require(rows==target and body[start:start+len(target)]==target,f"{name} unexpected evidence")
    require(body[start+len(target)].startswith("$finish called"),f"{name} post-check evidence changed")


def audit(folder=ROOT/"logs"):
    for name in ALL:
        check(name,(folder/(name+".log")).read_text(encoding="utf8"))
    print("PASS 12 classroom records: compile failure, repaired gate, five counter trials, five controls")


if __name__=="__main__":
    audit()
