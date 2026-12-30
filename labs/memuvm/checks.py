"""Independent semantic checks for both archived and new transcripts."""
from hashlib import sha256
from datetime import datetime
import json
import re

from runtime import ROOT,TOOLS,VERSIONS,REV

META=json.loads((ROOT/"source.json").read_bytes())
VENDOR=ROOT/"vendor/memuvm"
RTL="rtl/sync_memory.sv"
COMPILE="iverilog -g2012 -s probe -o probe.vvp rtl/sync_memory.sv probe.sv"
COUNTS={1:(77,61),17:(66,72),42:(67,71)}
SUCCESS="PASS memuvm | upstream=3/3 | checked_ops=414 | input vectors=32768 | readbacks=524288 | trace=12"
DETECTED="DETECTED memuvm | UVM RDATA 2785001ps HOLD 2795001ps | cell0 tick=7 RDATA tick=9 HOLD tick=10"


def check(value,why):
    if not value:
        raise ValueError(why)


def sha(data):
    return sha256(data).hexdigest()


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="74f6912de7dedbd44e9e21990340b756eb164afe7111abc069c9ccf0c783499a","Source manifest")
    files={p.relative_to(VENDOR).as_posix():p.read_bytes() for p in VENDOR.rglob("*") if p.is_file()}
    check(len(files)==24 and {name:sha(raw) for name,raw in files.items()}==META["files"],"Upstream sources")
    check(b"MIT License" in files["LICENSE"] and b"UVM Memory Project Contributors" in files["LICENSE"],"License")
    check(REV.encode() in files["scripts/setup_uvm.sh"],"Wrong UVM dependency")
    return files


def mutate(raw):
    old=b"if (!rst_n) begin"
    check(raw.count(old)==1,"Mutation site")
    return raw.replace(old,old+b"\n      if (req && we) mem[addr] <= wdata;")


def seeds(fault):
    return (1,) if fault else tuple(COUNTS)


def names(fault):
    mark=".fault.log" if fault else ".log"
    out={"build.log":"build"+mark}
    out.update({f"run_seed_{s}.log":f"seed-{s}"+mark for s in seeds(fault)})
    return out


def build(text):
    base=re.match(r"^%Warning-TIMESCALEMOD: (/tmp/memuvm-[a-z0-9_]+)/chip/src/uvm_pkg\.sv:54:9: Timescale missing",text)
    check(base,"Expected single TIMESCALEMOD in external UVM")
    path=base.group(1)
    check(len(re.findall(r"(?im)^(?:%|.*\b(?:warning|error|fatal):)",text))==1,"Unexpected compiler diagnostic")
    for token in [path+"/chip/src/dpi/uvm_dpi.cc",path+"/p/rtl/sync_memory.sv:2:8:",
                  "uvm_dpi.o","verilated_vpi.o","-o Vtop","make[1]: Leaving directory",
                  "V e r i l a t i o n   R e p o r t: "+VERSIONS["verilator --version"],"- Verilator: Walltime "]:
        check(token in text,"Incomplete build: "+token)
    return path


def seed_report(text,seed,path,fault):
    check("Accellera:1800.2:UVM:2020.3.2" in text and text.count("Running test mem_test...")==1,
          "UVM implementation/test")
    check(text.count("--- UVM Report Summary ---")==1 and text.count("Verilog $finish")==1 and
          "R e p o r t: Verilator 5.052" in text,"Missing UVM finish")
    rows=text.splitlines()
    start=rows.index("UVM_INFO @ 0: reporter [RNTST] Running test mem_test...")+1
    end=rows.index("--- UVM Report Summary ---")
    prefix=path+"/p/tb/mem_pkg.sv"
    report=(f"UVM_INFO {path}/chip/src/base/uvm_report_server.svh(1009) @ 2820000: "
            "reporter [UVM/REPORT/SERVER] ")
    if fault:
        expected=[f"UVM_ERROR {prefix}(144) @ 2785001: uvm_test_top.env.sb [RDATA] addr=0 expected=58 got=a7",
                  f"UVM_ERROR {prefix}(128) @ 2795001: uvm_test_top.env.sb [HOLD] read data changed without read: expected=58 got=a7"]
    else:
        writes,reads=COUNTS[seed]
        expected=[f"UVM_INFO {prefix}(268) @ 2820000: uvm_test_top [RESULT] PASS: writes={writes} reads={reads} resets=5 checked_ops=138"]
    check(rows[start:end]==expected+[report],"Unexpected UVM result or timestamp")
    severity=(2,0,2,0) if fault else (3,0,0,0)
    for name,count in zip(("INFO","WARNING","ERROR","FATAL"),severity):
        lines=[line for line in rows if line.startswith("UVM_"+name) and line!=report]
        check(len(lines)==count+1 and lines[-1]=="UVM_"+name+" :    "+str(count),"UVM_"+name+" count")
    ids=["HOLD","RDATA"] if fault else ["RESULT"]
    check(rows[end+8:end+8+len(ids)+2]==["["+name+"]     1" for name in ids+["RNTST","UVM/RELNOTES"]],"UVM IDs")
    check(text.count("PASS:")==int(not fault) and not re.search(r"(?im)^%|watchdog timeout|\$fatal",text),"Unexpected UVM failure")
    return expected


def signals(fault):
    # tick, decimal time in ps, pins, and debug state at posedge + 1 ps.
    dataset=[("000","0","00","00"),("111","0","58","00"),("101","0","58","00"),
             ("110","0","00","58"),("111","f","c3","58"),("110","f","00","c3"),
             ("000","f","00","00"),("011","0","a7","00"),("101","0","a7","00"),
             ("110","0","00","58"),("100","0","00","58"),("110","f","00","c3")]
    for tick,(ctrl,a,d,want) in enumerate(dataset):
        valid=int(ctrl=="110")
        model="xx" if tick==0 else "58"
        data="a7" if fault and tick>=9 else want
        cell="a7" if fault and tick>=7 else model
        yield (f"TRACE tick={tick} ps={tick*10000+5001} rst_n={ctrl[0]} req={ctrl[1]} we={ctrl[2]} addr={a} "
               f"wdata={d} valid={valid} data={data} exp_valid={valid} exp_data={want} cell0={cell} model0={model}")
        if fault and tick==9:
            yield "MISMATCH RDATA tick=9 expected=58 got=a7"
        if fault and tick==10:
            yield "MISMATCH HOLD_OR_RESET tick=10 expected=58 got=a7"
            yield "FATAL: probe.sv:44: RESPONSE tick=10 errors=2"
            yield "       Time: 105001  Scope: probe.cycle"
            yield "EXIT 1"
            return
    yield "TIMELINE PASS cycles=12"
    yield "probe.sv:86: $finish called at 115001 (1ps)"
    yield "EXIT 0"


def expected(folder,fault):
    files=sources()
    artifacts=names(fault)
    path=build((folder/artifacts["build.log"]).read_text("utf8"))
    yield from ["$ make check","bash -n scripts/setup_uvm.sh","bash -n scripts/run.sh","bash -n scripts/run_seed.sh",
                "EXIT 0","$ make export","python3 scripts/export_eda.py",
                "Generated eda_playground/design.sv and testbench.sv","EXIT 0","EXPORT identical files=24"]
    if fault:
        yield "MUTATION RESET_WRITE sha256="+sha(mutate(files[RTL]))
    for seed in seeds(fault):
        raw=(folder/artifacts[f"run_seed_{seed}.log"]).read_text("utf8")
        lines=seed_report(raw,seed,path,fault)
        yield ("$ make run" if seed==1 else "$ make seed")+f" SEED={seed}"
        yield ("bash scripts/run.sh " if seed==1 else "bash scripts/run_seed.sh ")+str(seed)
        if not fault:
            yield from lines
        yield "UVM_ERROR :    "+("2" if fault else "0")
        yield "UVM_FATAL :    0"
        if fault:
            yield "make: *** [Makefile:15: run] Error 1"
        yield "EXIT "+("2" if fault else "0")
    for filename in artifacts.values():
        yield "EVIDENCE "+filename+" sha256="+sha((folder/filename).read_bytes())
    yield "$ "+COMPILE
    yield "EXIT 0"
    if not fault:
        yield "$ vvp probe.vvp"
        for value in range(8):
            yield f"CROSS rst_n_req_we={value:03b} address_data=4096"
        yield "SWEEP PASS vectors=32768 cycles=1081345 readbacks=524288"
        yield "probe.sv:86: $finish called at 10813445001 (1ps)"
        yield "EXIT 0"
    yield "$ vvp probe.vvp +trace"
    yield from signals(fault)


def validate(folder,raw,fault):
    head,body=raw.split("BEGIN CHECKS\n")
    rows=head.splitlines()
    check(rows[0]==META["repo"]+" @ "+META["commit"] and
          datetime.fromisoformat(rows[1]).utcoffset().total_seconds()==0,"Revision or UTC timestamp")
    check(sha(("\n".join(rows[2:13])+"\n").encode())=="d537012491e601d10e7397fa6a2eaa2797ee4af5343d382c6357315ce64ee129",
          "Compiler package signatures")
    check(rows[13:]==["VERIFIED "+name+" "+detail[1] for name,detail in TOOLS.items()]+
          ["UVM_HOME CHIPS Alliance "+REV]+list(VERSIONS.values()),"Tool versions")
    actual,want=body.splitlines(),list(expected(folder,fault))
    for i,(a,b) in enumerate(zip(actual,want),1):
        check(a==b,f"Record {i} read {a}, expected {b}")
    check(len(actual)==len(want),"Missing or excess records")
    return DETECTED if fault else SUCCESS
