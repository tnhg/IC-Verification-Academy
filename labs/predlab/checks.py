"""Pin source files and build arguments, and verify every event of each XSim case."""
from pathlib import Path
import hashlib
import json
import re
from model import expected

ROOT=Path(__file__).resolve().parent
LAB=next(p/"labs/apbsram" for p in ROOT.parents if (p/"labs/apbsram/source.json").is_file())
CACHE=ROOT/".runs"
CASES=("normal","busy","quiet","alias","reset")
CMD=("xsim","pred_wdata","-R","-f","case.args","-sv_seed","1")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(value,why):
    if not value:raise ValueError(why)


def source():
    manifest=(LAB/"source.json").read_bytes()
    verify(sha(manifest)=="6009d8b2afdc7bf9b9c40b56d10a90a4247c0c1f961de5881c8f6a3ab4849cc3","Source manifest changed")
    meta=json.loads(manifest)
    header="UPSTREAM "+meta["repo"]+" "+meta["commit"]+"\n"
    files={}
    for f in meta["files"]:
        rel=f["path"]
        if rel.startswith("rtl/") and rel.endswith(".sv"):
            data=(LAB/"vendor/apbsram"/rel).read_bytes()
            verify(sha(data)==f["sha256"],"RTL mismatch "+rel)
            files[Path(rel).name]=data
    verify(len(files)==3,"Missing original RTL")
    files["fixture.sv"]=(ROOT/"fixture.sv").read_bytes()
    verify(sha(files["fixture.sv"])=="703a4573e63ba5437cc2f000113e846652c7e38c088cc4dbd3789c68cdbdebb4","Wrong fixture")
    for name,data in files.items():
        header+=f"SOURCE {name} SHA256 {sha(data)}\n"
    return files,header


def build_cmds(files):
    return [("xvlog","-sv","-L","uvm",*files.keys()),
            ("xelab","-L","uvm","pred_top","-s","pred_wdata","-mt","2","-timescale","1ns/1ps")]


def validate(mode,text):
    verify(mode in CASES,"Unknown scenario")
    files,header=source()
    verify(text.startswith(header+"$ xvlog "),"Unexpected source, mutation or commit")
    lines=text.splitlines()
    cmds=[*build_cmds(files),CMD]
    verify([l for l in lines if l.startswith("$ ")]==["$ "+" ".join(c) for c in cmds],"Wrong commands")
    verify([l for l in lines if l.startswith("EXIT ")]==["EXIT 0"]*3,"Bad tool exit")
    verify([l for l in lines if l.startswith("INFO: [VRFC 10-2263]")]==[
        f'INFO: [VRFC 10-2263] Analyzing SystemVerilog file "{name}" into library work' for name in files],"Compile inventory")
    verify("Built simulation snapshot pred_wdata\nEXIT 0\ncase.args\n-testplusarg CASE="+mode+"\n" in text,"Missing snapshot or case")
    markers=("Vivado Simulator v2023.2","****** xsim v2023.2 (64-bit)","UVM-1.2",
             f"# xsim {{pred_wdata}} -testplusarg CASE={mode} -autoloadwcfg -runall -sv_seed 1",
             "Time resolution is 1 ps","run -all","UVM_INFO @ 0: reporter [RNTST] Running test prediction_test...")
    verify(all(lines.count(m)==1 for m in markers),"Tool version or run identity")
    warn="WARNING: [XSIM 43-4468] File : <uvm>/xlnx_uvm_package.sv, Line : 25994, RANDC variable size more than 8 bits. This will be treated as a RAND variable instead."
    verify([l for l in lines if re.match(r"^(?:WARNING|ERROR|CRITICAL WARNING|FATAL):",l)]==[warn],"Unexpected build diagnostic")
    start=lines.index(markers[-1])+1
    verify(not any(re.match(r"^(?:PRED_|UVM_(?:WARNING|FATAL|ERROR)|\$(?:fatal|finish))",l) for l in lines[:start]),"Unexpected early event")
    verify(lines[start]=="UVM_INFO <uvm>/xlnx_uvm_package.sv(20867) @ 0: reporter [UVM/COMP/NAMECHECK] This implementation of the component name checks requires DPI to be enabled","Unexpected package notice")
    rows,summary=expected(mode)
    actual=lines[start+1:-2]
    for i,(observed,target) in enumerate(zip(actual,rows),start+2):
        verify(observed.rstrip()==target.rstrip(),f"{mode} line {i} expected {target!r}, got {observed!r}")
    verify(len(actual)==len(rows) and re.fullmatch(r"INFO: \[Common 17-206\] Exiting xsim at [A-Za-z]{3} [A-Za-z]{3} +\d{1,2} \d\d:\d\d:\d\d \d{4}\.\.\.",lines[-2]) and lines[-1]=="EXIT 0","Missing or extra test output")
    return summary
