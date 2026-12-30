"""Check active proof obligations and replay every reported SMT witness."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

from oracle import LETTERS, TIMELINE, check, single, multi, obligations, explore

JOBS=("mesi_line","mesi_line_cover","mesi_multi_cache","mesi_multi_cache_cover","activation")
TOP="mesi_multi_cache"
MUTANT="ST_M: state <= snoop_readex ? ST_I : ST_M;"


def jobs(fault):
    return [TOP] if fault else JOBS


def config(job):
    return TOP+"_cover" if job=="activation" else job


def taskdir(work,job):
    return work/("checks" if job=="activation" else "upstream")/"formal"


def archive(work,target,fault):
    with ZipFile(target,"w",ZIP_DEFLATED,compresslevel=6) as out:
        for job in jobs(fault):
            folder=taskdir(work,job)/config(job)
            for path in sorted(folder.rglob("*")):
                if not path.is_file():
                    continue
                rel=path.relative_to(folder).as_posix()
                if rel in ("status","PASS","FAIL","config.sby","logfile.txt","model/design_smt2.smt2") or (
                    rel.startswith(("engine_0/","src/")) and path.suffix in (".vcd",".txt",".v",".smtc",".yw")):
                    out.writestr(job+"/"+rel,path.read_bytes())


@dataclass(frozen=True)
class Sample:
    step:int
    rst:int
    rd:int
    wr:int
    state:str
    bus_r:int
    bus_w:int


def vcd(data,peer=True,fault=False):
    """Use complete SMT steps only. The final clock-only marker carries no state."""
    module=TOP if peer else "mesi_line"
    scope=[]
    ids={}
    frames=[]
    values={}
    time=None
    for line in data.splitlines()+["#-1"]:
        if line.startswith("$scope "):
            scope.append(line.split()[2])
        elif line.startswith("$upscope"):
            scope.pop()
        elif line.startswith("$var ") and (scope==[module] or not scope):
            _,_,width,key,name,_=line.split()
            ids[key]=(name,int(width))
        elif line.startswith("#"):
            if "rst_n" in values:
                step=values["smt_step"]
                check(step==len(frames) and time==step*10,"Nonconsecutive witness")
                def bus(name):
                    return sum(values[f"{name}<{k}>"]<<k for k in range(3))
                if peer:
                    state="".join(LETTERS[values[f"state<{k}>"]] for k in range(3))
                    br,bw=bus("issue_busrd"),bus("issue_busrdx")
                else:
                    state=LETTERS[values["state"]]
                    br,bw=values["snoop_read"],values["snoop_readex"]
                frames.append(Sample(step,values["rst_n"],values["cpu_read"],values["cpu_write"],state,br,bw))
            values={}
            time=int(line[1:])
        elif line.startswith("b"):
            bits,key=line[1:].split()
            if key in ids:
                name,width=ids[key]
                check(len(bits)==width and set(bits)<={"0","1"} and name not in values,"Witness bits")
                values[name]=int(bits,2)
    check(frames and frames[0].rst==0,"Missing assumed reset")
    expected="III" if peer else "I"
    for row in frames:
        if not row.rst:
            expected="III" if peer else "I"
        if fault and row.step==3:
            check(expected=="ISS" and row.state=="IMS","Counterexample shape")
        else:
            check(row.state==expected,"State mismatch "+repr(row)+" vs "+expected)
        if not row.rst:
            continue
        if peer:
            expected,br,bw=multi(row.state,row.rd,row.wr)
            check((br,bw)==(row.bus_r,row.bus_w),"Witness request bus")
        else:
            expected=single(row.state,row.rd,row.wr,row.bus_r+2*row.bus_w)
    return frames


def prove(smt,run,report,peer):
    names=re.findall(r"^; yosys-smt2-assert \d+ (\S+)",smt,re.M)
    assumptions=re.findall(r"^; yosys-smt2-assume \d+ _witness_\.check_assume_\w+_v_(\d+)_",smt,re.M)
    if peer:
        lines=Counter(int(n) for n in re.findall(r"^; yosys-smt2-assert \d+ .*?mesi_multi_cache\.v:(\d+)",smt,re.M))
        check(len(names)==25 and "mutex_modified" in names and
              lines=={n:3 for n in (98,102,136,139,142,145,148,154)},"Original multi-cache assertions")
        check(Counter(assumptions)=={"60":1,"67":3,"85":1},"Multi-cache assumptions")
    else:
        check(names==["valid_encoding"] and sorted(assumptions)==["44","47","48"],"Single-cache properties")
    for phase in ("assumptions","assertions"):
        check(re.findall("Checking "+phase+r" in step (\d+)\.",run)==list(map(str,range(20))),"Base case "+phase)
    for step in ("basecase","induction"):
        check(f"returned pass for {step}" in report and f"engine_0.{step}: finished (returncode=0)" in run,step)
    check(run.count("Solver: yices")==2 and "Temporal induction successful." in run
          and "successful proof by k-induction." in report,"Incomplete induction")
    return f"assertions={len(names)} base=0..19 induction=PASS"


def hit(name,labels,frames):
    prev,cur=frames[-3:-1]
    check(cur.rst==1,"Disabled cover")
    if name in ("reach_exclusive","reach_shared","reach_modified"):
        return cur.state==name[6].upper()
    if name=="reach_two_shared":
        return cur.state.startswith("SS")
    if name=="reach_three_shared":
        return cur.state=="SSS"
    if name=="cover_ownership_transfer":
        return prev.rst and prev.state=="MII" and cur.state=="SSI" and prev.bus_r==2
    if name=="concurrent_shared_reads":
        return cur.state.startswith("SS") and cur.rd&3==3
    if name.startswith("c"):
        return prev.rst and name in set(obligations(prev.state,prev.rd,prev.wr))
    # In this pinned Yosys build, generate instances are numbered in declaration order.
    prefix,number=name.rsplit("_",1)
    line=int(prefix.rsplit("_",1)[1])
    group=sorted(int(n.rsplit("_",1)[1]) for n in labels if n.startswith(prefix+"_"))
    check(len(group)==3,"Unexpected cover expansion")
    k=group.index(int(number))
    if line in (166,167,168):
        return cur.state[k]=="SEM"[line-166]
    pair=prev.state[k]+cur.state[k]
    return prev.rst and ((line==172 and pair=="EM") or (line==174 and pair=="MI"))


def coverage(smt,run,report,peer,extra,waves):
    names=re.findall(r"^; yosys-smt2-cover \d+ (\S+)",smt,re.M)
    count=55 if extra else 19 if peer else 3
    check(len(names)==len(set(names))==count and run.count("Solver: yices")==1 and
          run.count(" Reached cover statement in step ")==count,"Cover inventory")
    reached=[]
    used=set()
    example=None
    for block in report.split("cover trace: engine_0/")[1:]:
        path=block.splitlines()[0]
        check(path in waves and path not in used,"Duplicate or missing trace")
        used.add(path)
        frames=vcd(waves[path],peer)
        marks=re.findall(r"reached cover statement \w+\.(\S+) at .*? in step (\d+)",block)
        check(marks,"Empty cover trace")
        for label,step in marks:
            check(label in names and int(step)==len(frames)-1 and hit(label,names,frames),path+" "+label)
            reached.append(label)
            if label=="cover_ownership_transfer":
                example=waves[path]
    check(Counter(reached)==Counter(names) and used==set(waves),"Missing cover or unexpected trace")
    if extra:
        obligations_seen={x for x in names if re.match(r"c[012]_",x)}
        check(obligations_seen==set(explore(True)[2]) and len(obligations_seen)==36,"Missing antecedent")
    return f"reached={len(names)} witnesses={len(waves)}",example


def counterexample(run,report,waves):
    check("returned FAIL for basecase" in report and "BMC failed!" in run,"No base-case failure")
    failed=re.findall(r"failed assertion .*?mesi_multi_cache.v:(\d+).*?in step (\d+)",report)
    check(sorted(failed)==[("102","4"),("148","4")] and set(waves)=={"trace.vcd"},"Unexpected obligations")
    data=waves["trace.vcd"]
    frames=vcd(data,True,True)
    check(len(frames)==5 and [(r.rst,r.rd,r.wr) for r in frames[:4]]==TIMELINE[:4],"Counterexample inputs")
    return "basecase=FAIL P2=P8=step4 first_bad_state=step3",data


def inspect(folder,fault,files):
    label="formal.fault" if fault else "formal"
    log=(folder/(label+".log")).read_text("utf8")
    check(not re.search(r"(?:Warning:|ERROR:|Traceback|UNKNOWN|TIMEOUT|SKIPPED)",log,re.I),"Unexpected diagnostic")
    records=[]
    sample=None
    with ZipFile(folder/(label+".zip")) as z:
        paths=z.namelist()
        check(len(paths)==len(set(paths)) and {k.split("/")[0] for k in paths}==set(jobs(fault)),"Archive inventory")
        check(z.testzip() is None,"Corrupt archive")
        for job in jobs(fault):
            def read(name):
                return z.read(job+"/"+name).decode("utf8")
            spec=config(job)
            peer=spec.startswith(TOP)
            status="FAIL" if fault else "PASS"
            rc=2 if fault else 0
            cfg=files["formal/"+spec+".sby"].decode("utf8")
            check(read("config.sby").strip()==cfg.strip(),"Changed .sby")
            for name in ([TOP+".v","mesi_cache_core.v"] if peer else ["mesi_line.v"]):
                raw=files["rtl/"+name].decode("utf8")
                if job=="activation" and name==TOP+".v":
                    from oracle import activation
                    raw=raw.replace("endmodule",activation()+"endmodule")
                if fault and name=="mesi_cache_core.v":
                    raw=raw.replace(MUTANT.replace(": ST_M;",": ST_S;"),MUTANT)
                check(read("src/"+name)==raw,"Changed formal RTL")
            report,run=read(status),read("logfile.txt")
            check(read("status").split()[0]==status and run.endswith(f"DONE ({status}, rc={rc})\n"),
                  "Wrong formal status")
            check(f"$ [{job}] sby -f {spec}.sby\n" in log and f"DONE ({status}, rc={rc})\nEXIT {rc}\n" in log,
                  "Wrong invocation")
            check(not re.search(r"Warning:|ERROR:|TIMEOUT|UNKNOWN|SKIPPED",run,re.I),"Formal diagnostic")
            smt=read("model/design_smt2.smt2")
            waves={name.split("/")[-1]:z.read(name).decode("utf8") for name in paths
                   if name.startswith(job+"/engine_0/") and name.endswith(".vcd")}
            if fault:
                detail,sample=counterexample(run,report,waves)
            elif spec.endswith("_cover"):
                detail,witness=coverage(smt,run,report,peer,job=="activation",waves)
                if job==TOP+"_cover":
                    sample=witness
            else:
                check(not waves,"Unexpected proof traces")
                detail=prove(smt,run,report,peer)
            records.append(f"FORMAL {job} {status} {detail}")
    check(sample and log.count("\nEXIT ")==len(records),"Missing waveform")
    return records,sample
