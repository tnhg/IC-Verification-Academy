"""Reconcile every requested seed, JUnit outcome, scoreboard and coverage bin offline."""
from collections import Counter
from random import Random
from datetime import datetime
from xml.etree.ElementTree import fromstring
import csv
import json
import re
import tarfile

from contract import (META, COMMANDS, DISPLAY, FAULT, check, sha, compile_cmd)

CFG={"2x2":29,"2x2_xor":29,"3x2":37,"4x4":62,"4x4_xor":62,"8x4":103,"8x8_xor":171,
     "32x32":2165,"32x32_xor":2165}
TESTS=("","Smoke","ParallelBanks","SameBankConflict","RespStall","Fairness","ResetMidTraffic",
       "Hazard","AddrCorners","MappingAlias","Random","Stress","WarpConflictStudy","CoverageClosure")
T={i:f"T{i}_{TESTS[i]}Test" for i in range(1,14)}
RANDOM={4,6,7,10,11}
MUTANTS={"ARB_NO_ROTATE":({3,4,5,6,10},"CHK_ARB"),"ARB_SKIP":({3,4,5,6,10},"CHK_ARB"),
         "ARB_DOUBLE":({3,4,5,6,10},"AST_GNT_ONEHOT"),"RESP_NOHOLD":({3,4,6,10},"CHK_STABLE"),
         "READY_NO_STALL":({3,4,5,6,9,10},"AST_ONE_OUTSTANDING"),"MAP_ALIAS":({3,4,5,6,9,10},"CHK_DATA"),
         "PERF_CONFLICT":({4,6,10},"CHK_PERF"),"PERF_STALL":({3,4,5,6,9,10},"CHK_PERF"),
         "ACCEPT_IN_RESET":({6},"AST_NO_ACCEPT_IN_RESET")}
FULL="PASS banks.full | matrix=1520/1520 | mutation=9/9 (41 of 54 runs trapped) | code coverage=23/23 | formal=3 proofs + 1 cover + 3 counterexamples | waves=1 | plot=16 rows | synth=5"
SUCCESS="PASS banks | smoke=15/15 | 4x4 bins=62/62 2x2_xor bins=27/29 | probe=PASS"
DETECTED="DETECTED banks | T4 cycle 6 CHK_ARB + CHK_SPUR | SVA AST_ONE_OUTSTANDING C2 | probe tick=5 C0"
VERDICTS={"banks":SUCCESS,"banks.full":FULL,"banks.fault":DETECTED}
SCORE=re.compile(r"Scoreboard: accepts=(\d+) \(rd=(\d+) wr=(\d+)\) responses=(\d+) checked_reads=(\d+) "
                 r"unknown_reads=(\d+) conflict_cycles=(\d+) stall_cycles=(\d+) arb_checks=(\d+) resets=(\d+) ERRORS=(\d+)")


def config(c):
    group=c.split("_")[0]
    words={"2x2":64,"3x2":64,"8x8":512,"32x32":4096}.get(group,256)
    return f"{group}_w{words}_"+("xor" if c.endswith("xor") else "lin")



def t12(c):
    """Independent workload counts from the pinned address rules. No imports from the DUT testbench."""
    clients,banks=map(int,c.split("_")[0].split("x"))
    words=int(config(c).split("_w")[1].split("_")[0])
    xor=c.endswith("_xor")
    def bank(addr):
        return ((addr%banks)^((addr//banks)%banks)) if xor else addr%banks
    def length(words):
        return max(Counter(bank(addr) for addr in words).values())
    rows={}
    for k in (1,2,4,8,16,32,64,128,3,17,31,33):
        rows["contiguous" if k==1 else "stride_"+str(k)]=length((k*i)%words for i in range(clients))
    rows["column_read"]=length((32*i+5)%words for i in range(clients))
    rows["padded_column"]=length((33*i+5)%words for i in range(clients))
    rng=Random(1234)
    rows["random"]=length(rng.sample(range(words),clients))
    # Every row has exactly one bank-zero word. Its low digit is row % banks in XOR mode.
    indices=rng.sample(range(words//banks),clients)
    rows["hot_bank"]=length(row*banks+(row%banks if xor else 0) for row in indices)
    return rows


def single(data,d,c,i,seed,negative=None):
    """Require one named test and the right seed, not just an exit code or a green table."""
    test=T[i]
    x=fromstring(data[d+"/results.xml"])
    suite,=list(x.iter("testsuite"))
    case,=list(x.iter("testcase"))
    fail=int(bool(negative))
    check(suite.get("tests")=="1" and suite.get("errors")==suite.get("skipped")=="0"
          and suite.get("failures")==str(fail) and case.get("name")==test and case.get("classname")=="test_scratchpad"
          and len(case.findall("failure"))==fail and not case.findall("error") and not case.findall("skipped"),d+" XML")
    props={p.get("name"):p.get("value") for p in case.iter("property")}
    check(props.get("random_seed")==str(seed) and float(props["sim_time_duration"])>0,d+" seed/time")
    log=data[d+"/sim.log"].decode()
    check(f"running test_scratchpad.{test} (1/1)" in log and
          f"test_scratchpad.{test} "+("failed" if fail else "passed") in log and
          f"TESTS=1 PASS={1-fail} FAIL={fail} SKIP=0" in log and log.count("TESTS=")==1 and
          f"Seeding Python random module with {seed}\n" in log and "Initialized cocotb v2.1.0" in log and
          "Running on Verilator version 5.052 " in log and "Using Python 3.11.14" in log and
          not re.search(r"ASM_REQ_STABLE|%Fatal:|Traceback.*\(most recent call last\).*ImportError",log),d+" transcript")
    if fail:
        check(negative in log and "test_scratchpad."+test+" passed" not in log,d+" missing detector")
        return
    check(not re.search(r"\bERROR\b|\b(?:AST|CHK)_[A-Z_]+|%Error:|Traceback",log) and
          all("DeprecationWarning: Passing Task objects to `Combine`" in l for l in log.splitlines() if " WARNING " in l),
          d+" unexpected diagnostic")
    score,=SCORE.findall(log)
    a,r,w,b,reads,unknown,conflict,stall,checks,resets,errs=map(int,score)
    dropped=a-b
    check(a==r+w and checks>0 and a>0 and unknown==errs==0 and 0<=r-reads<=dropped and
          (i==6 and 1<=resets<=4 and dropped<=(resets-1)*int(c.split("x")[0]) or
           i!=6 and resets==1 and dropped==0),d+" scoreboard")
    cov=json.loads(data[d+"/func_cov.json"])
    cfg=config(c)
    check(cov["meta"]["cfg"]==cfg and cov["meta"]["test"]==test and cov["group"]=="scratchpad_"+cfg
          and f"config {cfg}, seed {cov['meta']['seed']}\n" in log,d+" functional coverage identity")
    bins={(point,key):value for point,group in cov["points"].items() for key,value in group["hits"].items()}
    check(len(bins)==CFG[c] and all(type(n)==int and n>=0 for n in bins.values()),d+" bins")
    if i==12:
        rows=list(csv.DictReader(data[d+"/study.csv"].decode().splitlines()))
        predictions=t12(c)
        check([q["workload"] for q in rows]==list(predictions) and all(
            q["cfg"]==cfg and q["map"]==("xor" if c.endswith("_xor") else "linear") and
            q["measured_cycles"]==q["predicted_cycles"]==str(predictions[q["workload"]]) for q in rows),d+" conflict study")
    return bins,(a,b,reads)


def plan(full):
    if not full:
        return {("4x4",i,1) for i in T}|{("2x2_xor",10,1),("2x2_xor",12,1)}
    jobs=set()
    for c in CFG:
        k=12 if c.startswith("32x32") else 100
        for i in T:
            n=1 if i not in RANDOM else k if i==10 else k//4
            jobs.update((c,i,s) for s in range(1,n+1))
    return jobs


def regress(data,full):
    tier="full" if full else "smoke"
    path="results/regression/"+tier
    count=1520 if full else 15
    jobs=plan(full)
    summary=json.loads(data[path+"/summary.json"])
    rows=summary["results"]
    md=data[path+"/summary.md"].decode()
    check(len(jobs)==len(rows)==count and not data[path+"/failures.txt"].strip() and
          f"Simulations: **{count}**, passed **{count}**, failed **0**" in md and
          "Simulator: Verilator 5.052 " in md,"Regression counts")
    by_cfg={}
    counts=Counter()
    totals=[0,0,0]
    for row in rows:
        c,test,seed=row["cfg"],row["test"],row["seed"]
        i=int(test.split("_")[0][1:])
        jobs.remove((c,i,seed))
        d=f"{path}/runs/{c}__{test}__{seed}"
        check(row["ok"] is True and test==T[i] and row["out"]==d and
              row["repro"]==f"python3 scripts/sim.py --cfg {c} --test {test} --seed {seed}",d+" identity")
        bins,scores=single(data,d,c,i,seed)
        totals=[a+b for a,b in zip(totals,scores)]
        group=by_cfg.setdefault(c,Counter())
        group.update(bins)
        counts[c]+=1
    check(not jobs and set(summary["coverage"])==set(by_cfg),"Incomplete plan")
    check(totals==([1652787,1650381,559811] if full else [6150,6140,1749]),"Different scoreboard totals "+str(totals))
    for c,hits in by_cfg.items():
        hit=sum(v>0 for v in hits.values())
        pct=100*hit/len(hits)
        n=counts[c]
        check(len(hits)==CFG[c] and hit==(27 if c=="2x2_xor" and not full else CFG[c]) and
              pct==summary["coverage"][c] and f"| {c} | {n} | {n} | 0 | {pct:.1f}% |" in md,c+" bin union")


def mutations(data):
    md=data["results/mutation/summary.md"].decode()
    check("**9/9 mutants killed**" in md,"Mutation summary")
    for bug,(fails,tag) in MUTANTS.items():
        cfg="4x4_xor" if bug=="MAP_ALIAS" else "4x4"
        line,=[l for l in md.splitlines() if f"`BUG_{bug}` ({cfg})" in l]
        check(f"| YES | {len(fails)}/6 |" in line and tag in line,bug+" missing detector")
        for i in (3,4,5,6,9,10):
            d=f"results/mutation/runs/BUG_{bug}__{T[i]}"
            single(data,d,cfg,i,1,tag if i in fails else None)


def code_coverage(data):
    base="results/code_coverage/4x4"
    for i in T:
        for seed in range(1,4 if i in RANDOM else 2):
            d=f"{base}/runs/{T[i]}_{seed}"
            single(data,d,"4x4",i,seed)
            check(data[d+"/code_cov.dat"].startswith(b"# SystemC::Coverage-3"),d+" code coverage")
    md=data[base+"/summary.md"].decode()
    check("# Code coverage (4x4, 23 runs)" in md,"Code coverage jobs")
    total,hit=Counter(),Counter()
    for line in data[base+"/merged.dat"].split(b"\n"):
        if not line.startswith(b"C '"):
            continue
        page=re.search(rb"\x01page\x02v_([a-z]+)",line).group(1).decode()
        total[page]+=1
        hit[page]+=int(line.split()[-1])>0
    check(total==dict(line=30,branch=30,toggle=3132,user=6) and hit==dict(line=30,branch=29,toggle=2874,user=6),
          "Unexpected merged coverage")
    for k,n in total.items():
        check(f"| {k} | {hit[k]} | {n} | {100*hit[k]/n:.1f}% |" in md,"Coverage table "+k)
    check(re.search(rb"%000000 +else +perf_accepts <= '1;",data[base+"/annotated/scratchpad_top.sv"]),
          "Missing acceptance saturation branch")


def proofs(data):
    for key in ("n4","n8","n16","cover","no_rotate","skip","double"):
        fail=key in ("no_rotate","skip","double")
        d="formal/"+("mutant_" if fail else "rr_arbiter_")+key+"/"
        log=data[d+"logfile.txt"].decode()
        status="FAIL" if fail else "PASS"
        check(data[d+"status"].decode().split()[0]==status and f"DONE ({status}," in log,d+" verdict")
        if fail:
            line="74" if key=="double" else "89"
            check("returned FAIL for basecase" in log and "failed assertion" in log and
                  "at rr_arbiter.sv:"+line+"." in log and b"$enddefinitions" in data[d+"engine_0/trace.vcd"],d+" counterexample")
        elif key=="cover":
            tags=set(re.findall(r"summary: +reached cover statement (\S+)",log))
            check(len(tags)==4 and all(b"$enddefinitions" in data[d+f"engine_0/trace{i}.vcd"] for i in range(4)),
                  d+" non-vacuity")
        elif key=="n16":
            check("engine_0 (abc pdr) returned PASS" in log,d+" PDR")
        else:
            check("successful proof by k-induction" in log and "returned pass for basecase" in log and
                  "returned pass for induction" in log,d+" induction")
    synth=data["synth/results.md"].decode()
    for line in ("2 | 10 | 2 | 3","4 | 37 | 4 | 10","8 | 88 | 8 | 18","16 | 191 | 16 | 31","32 | 400 | 32 | 50"):
        check("| "+line+" |" in synth,"Synthesis table")


def upstream(data,name):
    if name=="banks.fault":
        d="results/runs/4x4_T4_RespStallTest_1"
        single(data,d,"4x4",4,1,"[SVA] AST_ONE_OUTSTANDING client 2")
        log=data[d+"/sim.log"].decode()
        locations=[log.index(s) for s in ("60.00ns ERROR","CHK_ARB: cycle 6: req_ready=[1, 1, 1, 1] predicted=[1, 1, 0, 1]",
                   "CHK_SPUR: cycle 6 client 2: accepted with a response still outstanding",
                   "[70000] %Error: scratchpad_sva.sv:75:","[SVA] AST_ONE_OUTSTANDING client 2","70.00ns WARNING")]
        check(locations==sorted(locations),"T4 detector sequence")
    else:
        regress(data,name=="banks.full")
    if name=="banks.full":
        single(data,"results/runs/4x4_T10_RandomTest_7","4x4",10,7)
        single(data,"results/runs/4x4_T3_SameBankConflictTest_1","4x4",3,1)
        check(len(data["results/runs/4x4_T3_SameBankConflictTest_1/dump.fst"])>1024,"FST")
        png=data["docs/img/conflict_study.png"]
        check(png.startswith(b"\x89PNG\r\n\x1a\n") and len(png)>10000,"Study figure")
        study=data["docs/conflict_study.md"].decode()
        series=[]
        for c in ("32x32","32x32_xor"):
            csvpath=f"results/regression/full/runs/{c}__{T[12]}__1/study.csv"
            series.append({r["workload"]:r["measured_cycles"] for r in csv.DictReader(data[csvpath].decode().splitlines())})
        a,b=series
        check(len(a)==16 and set(a)==set(b) and all(f"| {k} | {a[k]} | {b[k]} |" in study for k in a),"T12 plot data")
        mutations(data)
        code_coverage(data)
        proofs(data)
    n=sum(p.startswith("results/") and p.endswith("/sim.log") for p in data)
    check(n=={"banks":15,"banks.fault":1,"banks.full":1599}[name],"Wrong number of simulation logs")



def transcript(raw,name):
    # Every requested tuple must also appear once on stdout. A good tarball
    # cannot compensate for skipped or failed commands in the driver transcript.
    fault=name=="banks.fault"
    full=name=="banks.full"
    if fault:
        check("FAIL  4x4 T4_RespStallTest seed=1  log: " in raw and
              "[55000] %Fatal: probe.sv:41: Assertion failed in probe: BANKS_SLOT" in raw and
              "%Error: probe.sv:41: Verilog $stop" in raw and raw.count("%Fatal:")==1 and
              raw.count("%Error:")==1,"Fault command outcome")
    else:
        check(not re.search(r"^FAIL |\] FAIL |%Fatal:|^ERROR:",raw,re.M),"Unexpected simulation error")
        rows=re.findall(r"^ +\[ *(\d+)/(\d+)\] PASS (\S+) +(\S+) +seed=(\d+) +[\d.]+s$",raw,re.M)
        jobs=plan(full)
        check(len(rows)==len(jobs),"Regression progress lines")
        expected={(c,T[i],seed) for c,i,seed in jobs}
        for index,(n,total,c,t,s) in enumerate(rows,1):
            check(int(n)==index and int(total)==len(jobs) and (c,t,int(s)) in expected,"Unexpected regression row")
            expected.remove((c,t,int(s)))
        check(not expected,"Missing progress lines")
    if full:
        from runtime import LZ4,YOSYS
        for s in ("PASS  4x4 T10_RandomTest seed=7","PASS  4x4 T3_SameBankConflictTest seed=1",
                  "SBY v0.52","Yosys 0.52 (git sha1","ABC 1.01","DEB liblz4-dev "+LZ4[1],
                  "DEB yosys23 "+YOSYS[1],"matplotlib-3.10.7","**9/9 mutants killed**","# Code coverage (4x4, 23 runs)"):
            check(s in raw,"Incomplete full transcript "+s)
        check(re.findall(r"^ok +(\w+).sby -> (\w+)$",raw,re.M)==
              [("rr_arbiter_"+k,"PASS") for k in ("n4","n8","cover","n16")]+
              [("mutant_"+k,"FAIL") for k in ("no_rotate","skip","double")],"Unexpected formal verdicts")


def validate(folder,raw,name):
    head=raw.splitlines()
    check(head[0]==META["repo"]+" @ "+META["commit"] and datetime.fromisoformat(head[1]).tzinfo is not None,
          "Source/date")
    check("pyuvm-5.0.0" in raw and "cocotb-2.1.0" in raw and "BEGIN CHECKS\n" in raw and
          not re.search(r"Traceback|%Error:|%Warning:|(?m:^WRONG )|make: \*\*\*",raw.replace(
              "%Error: probe.sv:","EXPECTED PROBE:" if name=="banks.fault" else "%Error: probe.sv:")),"Driver diagnostics")
    commands=re.findall(r"^\$ (.+)$",raw,re.M)
    exits=list(map(int,re.findall(r"^EXIT (-?\d+)$",raw,re.M)))
    fault=name=="banks.fault"
    wanted=COMMANDS[name]+([] if name=="banks.full" else [compile_cmd(fault),"./obj_dir/Vprobe"])
    check(commands==wanted and exits==([1,0,1] if fault else [0]*len(wanted)),"Commands or exit codes")
    transcript(raw,name)
    artifact=name+".tar.xz"
    path=folder/artifact
    data={}
    size=0
    with tarfile.open(path,"r:xz") as bundle:
        for member in bundle:
            size+=member.size
            check(member.isfile() and member.name not in data and size<96*1024*1024 and
                  not member.name.startswith("/") and ".." not in member.name.split("/"),"Archive member")
            data[member.name]=bundle.extractfile(member).read()
    check(f"EVIDENCE {artifact} files={len(data)} sha256={sha(path.read_bytes())}\n" in raw,"Evidence binding")
    for filename,key in DISPLAY[name].items():
        check((folder/filename).read_bytes()==data[key],"Display copy "+filename)
    for k,b in data.items():
        if k.endswith("/build.log"):
            check(not re.search(rb"fatal error:|%Error|%Warning|undefined reference|\*\*\*",b),k+" build error")
    upstream(data,name)
    if name=="banks.full":
        check("Yosys 0.23 (git sha1 7ce5011c24b)" in raw and "Z3 version 4.13.3" in raw,"Full tool versions")
    else:
        from oracle import validate_probe
        validate_probe(raw,fault)
    return VERDICTS[name]
