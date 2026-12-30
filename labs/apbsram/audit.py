"""Offline checks for the complete upstream tree, classroom traces and full regressions."""
import json
import re
import shlex
from setup_tools import ROOT,IV,META,MUTANT,MUT_SHA,check,digest,sources
from checks import validate
from stimulus import replay
from extended import CI,NOTE

LOGS={"apbsram.log","apbsram.fault.log","trials.json","mutants.json"}|{name+".log" for name in CI}
CODE={"setup_tools.py","run.py","probe.sv","model.py","checks.py","extended.py","stimulus.py","source.json"}
SIGN=CODE|{"logs/"+p for p in LOGS}


def edits(files):
    """Recreate the replacements in the pinned script without executing shell or sed."""
    for line in files["scripts/break_apb.sh"].decode().splitlines():
        if not line.startswith("mutate "):continue
        _,name,file,expr=shlex.split(line)
        if expr.startswith("0,/"):
            # Q changes the first occurrence only.
            expr=expr.split("/",2)[2]
        op,old,new,flags=expr.split("/")
        check(op=="s" and flags in ("","g"),"Unsupported edit")
        old=re.sub(r"\\(.)",r"\1",old)
        new=new.replace(r"\&","&")
        original=files["rtl/"+file].decode()
        pattern=" *".join(re.escape(part) for part in old.split(" *"))
        modified=re.sub(pattern,lambda _:new,original,count=0 if flags=="g" else 1)
        changed=[i for i,(a,b) in enumerate(zip(original.splitlines(),modified.splitlines()),1) if a!=b]
        check(bool(changed),"Ineffective edit "+name)
        yield name,file,changed,digest(modified.encode())


def verify_mutants(rows,expected):
    check(len(rows)==len(expected)==22,"Mutant count")
    for row,(name,file,lines,sha) in zip(rows,expected):
        check((row["id"],row["file"],row["lines"],row["sha256"])==(name,file,lines,sha),"Wrong edit "+name)
        check(row.get("compile_note")== (NOTE if name.startswith("M_") else None),"Compile note "+name)
        check(set(row)=={"id","file","lines","sha256","random","directed"}|({"compile_note"} if name.startswith("M_") else set()),"Unexpected fields")
        for mode in ("directed","random"):
            r=row[mode]
            rand=mode=="random"
            check(type(r["seed"]) is int and r["seed"]==int(rand),"Wrong mutation seed")
            m=re.fullmatch(r"FAIL: (.+): got ([0-9a-fA-FxX]{8}) expected ([0-9a-f]{8}) \(t=([1-9]\d*)\)",r["first"])
            check(m and m[2].lower()!=m[3] and int(m[4])<=(82236000 if rand else 23906000),"Not an actual mismatch "+name)
            if rand:check(m[1] in ("PRDATA","PSLVERR"),"Wrong random checker")
            check(re.fullmatch(r"RESULT: FAIL seed=1 checks=17109 errors=[1-9]\d*" if rand else
                               r"1163 checks, [1-9]\d* errors TESTS FAILED",r["result"]),"Missing completed result")
    check(rows[-1]["id"]==MUTANT and rows[-1]["sha256"]==MUT_SHA,"Fault identity")


def verify_trials(trials):
    check(len(trials)==200,"Seed count")
    for seed,row in enumerate(trials,1):
        check(all(type(i) is int and i>=0 for i in row.values()),"Noninteger trial")
        check(row["start_ok"]==row["ops"]+row["reset_busy"],"Outstanding or lost operation")
        check(replay(seed)==row,"Wrong seed events "+str(seed))
    totals={k:sum(t[k] for t in trials) for k in trials[0]}
    check((totals["checks"],totals["start_ok"],totals["ops"],totals["reset_busy"])==
          (3430103,78735,77862,873),"Unexpected regression")
    return totals


def verify_ci(logs,ids,totals):
    repo=META["repo"].split("github.com/")[1]
    for name,cmd in CI.items():
        if name=="directed":
            report=["1163 checks, 0 errors","ALL TESTS PASSED","tb/apb_tb.sv:290: $finish called at 23906000 (1ps)"]
        elif name=="random":
            counts=", ".join(f"{k}={v}" for k,v in totals.items() if k not in ("seed","checks"))
            report=[f"200 of 200 seeds passed, {totals['checks']} checks",
                    "events (summed over passing seeds): "+counts,"RANDOM REGRESSION PASSED"]
        else:
            mode="random" if name=="mut-random" else "directed"
            report=["caught:   "+key for key in ids]+["----",f"22 of 22 injected bugs detected ({mode} testbench)","ALL BUGS CAUGHT"]
        target=[repo+" "+META["commit"],IV,*("$ "+cmd).splitlines(),*report,"EXIT 0"]
        check(logs[name+".log"].splitlines()==target,"CI "+name)


def verify_short(logs,last):
    for name,fault in [("apbsram.log",False),("apbsram.fault.log",True)]:
        raw,verdict=logs[name].strip().rsplit("\n",1)
        check(validate(raw,fault)==verdict,"Wrong verdict "+name)
        if fault:
            for mode in ("directed","random"):
                check(last[mode]["first"] in raw.splitlines(),"Missing independent first mismatch "+mode)


def audit():
    files=sources()
    projects=json.loads((ROOT/"index.json").read_bytes())
    check(len(projects)==1,"Project count")
    item=projects[0]
    check(item["id"]=="apbsram" and item["command"]=="python labs/apbsram/run.py apbsram" and
          item["log"]=="logs/apbsram.log" and item["passed"]==2 and all(item[k]==META[k] for k in ("repo","commit","license")),"Project metadata")
    menu={x["path"] for x in item["files"]}
    check(len(menu)==len(item["files"]) and {"logs/apbsram.log","logs/apbsram.fault.log","logs/trials.json","logs/mutants.json","stimulus.py","probe.sv"}<=menu
          and all((ROOT/x).is_file() and ROOT in (ROOT/x).resolve().parents for x in menu),"Project menu")
    hashes=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(hashes)==SIGN and {p.name for p in (ROOT/"logs").iterdir()}==LOGS,"Evidence inventory")
    for name,h in hashes.items():check(digest((ROOT/name).read_bytes())==h,"Changed "+name)
    logs={name:(ROOT/"logs"/name).read_text("utf8") for name in LOGS}
    mutants=json.loads(logs["mutants.json"])
    verify_mutants(mutants,list(edits(files)))
    verify_short(logs,mutants[-1])
    totals=verify_trials(json.loads(logs["trials.json"]))
    verify_ci(logs,[row["id"] for row in mutants],totals)
    return "PASS apbsram | upstream=2 | probe=48 | seeds=200 checks=3430103 | mutants=22 directed+22 random"


if __name__=="__main__":
    print(audit())
