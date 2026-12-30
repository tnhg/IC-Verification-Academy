"""Validate the four fixed RAM testbenches, their source locations, UVM reports and observation times."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
TOP = next(p for p in ROOT.parents if (p/"labs/peripheral/source.json").is_file())
COMMIT = "d5a1ee7f30d06dfbb910a0aea5444253d8471245"
RAM = "labs/peripheral/vendor/ram/rtl/simple_dual_port_ram.sv"
RTL_SHA = "782356e75f0ec6aa3ef43ec052f0a7868310ecc6fbd78e41c652f434247ae2c1"
LICENSE_SHA = "fbc5895c725d6f57fd0399971c4cf61b2733cca17f3c567b9d03169104f399e2"
SOURCE = "src/classroom.sv"
SV_SHA = "4692fc3b3c02718bbeb1072601f99b40d91d62eacf3d1db9affc1e879fe2f24c"
IDS = ("normal","unwired","early","drop")
COMMANDS = (("xvlog","-sv","-L","uvm","classroom.sv"),
            ("xelab","-L","uvm","top","-s","ram_lab","-mt","4","-timescale","1ns/1ps"),
            ("xsim","ram_lab","-R","-f","test.args","-sv_seed","1"))
FAULTS = {
    "unwired": ("MISSING_LINK",175,"missing scoreboard traffic"),
    "early": ("READ_MISMATCH",177,"observed data differs"),
    "drop": ("MISSING_SAMPLE",173,"incomplete observation")
}
# we, write address, data, read address. The last transfer is a pure read.
PLAN = ((1,1,0x3c,1),(1,6,0xa5,1),(1,1,0xc3,1),(0,0,0,6))


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    paper = json.loads((TOP/"labs/peripheral/source.json").read_bytes())
    need(paper["commit"]==COMMIT and paper["files"]["rtl/simple_dual_port_ram.sv"]==RTL_SHA,
         "Wrong RAM source version")
    rtl = (TOP/RAM).read_bytes()
    src = (ROOT/SOURCE).read_bytes()
    license_text = (TOP/"labs/peripheral/vendor/ram/LICENSE").read_bytes()
    need(digest(rtl)==RTL_SHA and digest(license_text)==LICENSE_SHA,"Modified RAM or license")
    need(digest(src)==SV_SHA,"Unexpected classroom source")
    return {"simple_dual_port_ram.sv":rtl,"classroom.sv":src}


def header():
    return f"SOURCE {SOURCE} SHA256 {SV_SHA}\nSOURCE {RAM} SHA256 {RTL_SHA}\n"


def args_for(name):
    need(name in IDS,"Unrecognized mode")
    return f"-testplusarg CASE={name}\n"


def expected(name):
    """Independently derive the values just before and after synchronous updates."""
    need(name in IDS,"Bad mode")
    rows = [
        f"LAB_START ns=0 mode={name}",
        "LAB_BUILD ns=0 path=uvm_test_top.env children=4",
        f"LAB_LINK ns=0 driver=1 monitor={int(name!='unwired')}",
        "LAB_RAISE ns=0"
    ]
    samples=compared=errors=0
    ram={}
    for i,(we,wa,wd,ra) in enumerate(PLAN,1):
        drive=10*i
        rows.append(f"LAB_DRIVE ns={drive} n={i} we={we} wa={wa} wd={wd:02x} ra={ra}")
        if i==len(PLAN):
            rows.append(f"LAB_SEQ_END ns={drive} sent={i} samples={samples}")
            if name=="drop":
                end=drive
                break
        old=ram.get(ra,"xx")
        if we:
            ram[wa]=f"{wd:02x}"
        settled=ram[ra]
        sampled=old if name=="early" else settled
        rows.append(f"LAB_PIN ns={drive+6} ra={ra} rd={settled}")
        samples+=1
        rows.append(f"LAB_MON ns={drive+7} n={samples} ra={ra} rd={sampled}")
        end=drive+7
        if name!="unwired":
            compared+=1
            mismatch=int(sampled!=settled)
            errors+=mismatch
            rows.append(f"LAB_COMPARE ns={end} n={compared} want={settled} got={sampled} bad={mismatch}")
    rows.append(f"LAB_DROP ns={end} samples={samples}")
    values=dict(sent=len(PLAN),samples=samples,compared=compared,errors=errors,endNs=end)
    fields=f"sent={len(PLAN)} samples={samples} compared={compared} errors={errors} end_ns={end}"
    rows.append(f"RESULT case={name} {fields}")
    return rows,values


def check(name,log):
    traces,totals=expected(name)
    ns=totals["endNs"]
    ps=ns*1000
    fault=name!="normal"
    cmd=[" ".join(c) for c in COMMANDS]
    need(log.startswith(header()+"$ "+cmd[0]+"\n") and log.count("SOURCE ")==2,"Wrong source SHA")
    need(re.findall(r"^\$ (.+)$",log,re.M)==cmd,"Commands changed")
    need(re.findall(r"^EXIT.*$",log,re.M)==["EXIT 0"]*3 and log.endswith("EXIT 0\n"),"Tool failed")
    need(not re.search(r"(?mi)^(ERROR|FATAL|CRITICAL WARNING):|WATCHDOG|bad CASE",log),"Tool error")
    diagnostics=re.findall(r"^WARNING:.*$",log,re.M)
    need(len(diagnostics)==1 and "[XSIM 43-4468]" in diagnostics[0] and
         "xlnx_uvm_package.sv" in diagnostics[0] and "RANDC variable" in diagnostics[0],"Tool warning")
    args=args_for(name)
    markers=[
        "INFO: [VRFC 10-311] analyzing module simple_dual_port_ram",
        "INFO: [VRFC 10-311] analyzing module top","EXIT 0\n$ "+cmd[1],
        "Vivado Simulator v2023.2","Compiling package uvm.uvm_pkg","Compiling package work.ram_pkg",
        "Compiling module work.ram_if","Compiling module work.simple_dual_port_ram_default",
        "Compiling module work.top","Built simulation snapshot ram_lab",
        "EXIT 0\ntest.args\n"+args+"$ "+cmd[2],"****** xsim v2023.2 ",
        "# xsim {ram_lab} "+args.strip()+" -autoloadwcfg -runall -sv_seed 1\n",
        "\nrun -all\n","\nUVM-1.2\n",traces[0]+"\n","[RNTST] Running test ram_test...",
        traces[1]+"\n","[UVM/COMP/NAMECHECK] This implementation",
        "\n".join(traces[2:-1])+"\n",f"@ {ps}: reporter [TEST_DONE]",traces[-1]+"\n"
    ]
    code=""
    reports=[]
    if fault:
        code,line,why=FAULTS[name]
        reports=[f"UVM_ERROR classroom.sv({line}) @ {ps}: uvm_test_top [{code}] {why}"]
        markers.extend(reports)
    markers.extend([f"@ {ps}: reporter [UVM/REPORT/SERVER]","--- UVM Report Summary ---",
                    "** Report counts by severity","** Report counts by id",
                    f"$finish called at time : {ns} ns :","Exiting xsim at "])
    for marker in markers:
        need(log.count(marker)==1,"Missing or repeated evidence: "+marker[:100])
    positions=list(map(log.index,markers))
    need(positions==sorted(positions),"Reordered evidence")
    need(re.findall(r"^(?:LAB_.*|RESULT .*)$",log,re.M)==traces,"Wrong observation path")
    actual=re.findall(r"^UVM_(?:WARNING|ERROR|FATAL) (?! *:).*$",log,re.M)
    need(actual==reports,"Wrong UVM error type, count or time")
    ranks=[("INFO","4"),("WARNING","0"),("ERROR",str(int(fault))),("FATAL","0")]
    need(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$",log,re.M)==ranks,"UVM severity totals")
    ids=["RNTST","TEST_DONE","UVM/COMP/NAMECHECK","UVM/RELNOTES"]+([code] if code else [])
    need(sorted(re.findall(r"^\[([^]]+)\]\s+(\d+)$",log,re.M))==sorted((tag,"1") for tag in ids),
         "UVM ID totals")
    info=re.findall(r"^UVM_INFO .*?reporter \[([^]]+)\]",log,re.M)
    need(info==["UVM/RELNOTES","RNTST","UVM/COMP/NAMECHECK","TEST_DONE","UVM/REPORT/SERVER"]
         and log.count("UVM_INFO ")==6,"Unexpected UVM information records")
    return traces


def summary(name):
    traces,_=expected(name)
    prefix="PASS" if name=="normal" else "DETECTED"
    code=(" "+FAULTS[name][0]) if name in FAULTS else ""
    return f"{prefix} {name}{code} {traces[-1]}"


def load_manifest():
    src=sources()["classroom.sv"].decode().splitlines()
    doc=json.loads((ROOT/"manifest.json").read_bytes())
    need((doc["project"],doc["commit"],doc["source"],doc["rtl"])==("ram",COMMIT,SOURCE,RAM),"Manifest origin")
    parts=doc["components"]
    need([x["id"] for x in parts]==["interface","item","sequence","driver","monitor","scoreboard","env","test","top"],
         "Component list")
    for x in parts:
        kind={"interface":"interface","top":"module"}.get(x["id"],"class")
        first,last=x["line"],x["end"]
        need(0<first<last<=len(src) and src[first-1].strip().startswith(kind+" "+x["name"]) and
             src[last-1].strip()=="end"+kind and x["role"],"Bad component span")
    base=expected("normal")[0]
    for x in doc["steps"]:
        need(0<x["line"]<=x["end"]<=len(src) and any(x["anchor"] in s for s in base) and
             x["title"] and x["text"],"Bad learning step")
    need([c["id"] for c in doc["cases"]]==list(IDS),"Expected exactly four cases")
    for case in doc["cases"]:
        key=case["id"]
        traces,values=expected(key)
        need(case["result"]==traces[-1] and all(case[k]==n for k,n in values.items()),"Manifest result")
        need(case["code"]==(FAULTS[key][0] if key in FAULTS else "") and case["log"]==f"logs/{key}.log"
             and any(case["focus"] in s for s in traces) and case["detail"] and case["title"],"Case details")
    return doc


def audit(names=IDS):
    load_manifest()
    receipts=json.loads((ROOT/"evidence.json").read_bytes())
    required={SOURCE,"manifest.json",*(f"logs/{key}.log" for key in IDS)}
    need(set(receipts)==required and all(digest((ROOT/p).read_bytes())==receipts[p] for p in required),
         "Archive digest mismatch")
    builds=[]
    for name in names:
        need(name in IDS,"Unknown case")
        text=(ROOT/f"logs/{name}.log").read_bytes().decode()
        check(name,text)
        builds.append(text.split("\ntest.args\n",1)[0])
    need(len(set(builds))==1,"Case logs from different builds")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",nargs="?",choices=("all",*IDS),default="all")
    mode=parser.parse_args().mode
    chosen=IDS if mode=="all" else (mode,)
    audit(chosen)
    for name in chosen:
        print(summary(name))
