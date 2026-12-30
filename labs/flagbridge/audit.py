"""Independent field-policy, timestamp, serialization and report checks."""
import argparse
import json
import re
from pathlib import Path
from inputs import BASE, MODES, REVISIONS, ROOT, SCENES, check, core31, header, sha, sources

LIB = {"x12": "UVM-1.2", "a31": "Accellera:1800.2:UVM:2020.3.1",
       "a31-readme": "Accellera:1800.2:UVM:2020.3.1",
       "a31-legacy": "Accellera:1800.2:UVM:2020.3.1", "v32": "Accellera:1800.2:UVM:2020.3.2"}
VEC = (("none",1,2,0xa5,0x11),("stamp",1,2,0xa5,0x22),("address",1,5,0xa5,0x11),
       ("value",1,2,0x5a,0x11),("write",0,2,0xa5,0x11))
# Only the three operations measured here. A "-" masks the named operation.
FLAGS = {"legacy_stamp": "-compare", "explicit_stamp": "all -compare", "default_stamp": "all",
         "compare_stamp": "compare", "copy_stamp": "copy", "zero_stamp": ""}


def probes(mode):
    legacy = mode in ("x12","a31-legacy")
    overhead,reserved = (0,0) if mode=="x12" else (4,64)
    out = [f"FLD_LEGACY ns=0 source=5a copied={'5a' if legacy else 'cc'} equal=1 bits={overhead+8*legacy}",
           f"FB_BASE version={LIB[mode]} bits={overhead} size={overhead+reserved}"]
    for kind,flag in FLAGS.items():
        words = flag.split()
        def on(op):
            return (legacy or "all" in words or op in words) and "-"+op not in words
        cp = "5a" if on("copy") else "cc"
        delta = 8*on("pack")
        out.append(f"FB_FLAG kind={kind} source=5a start=cc equal={int(not on('compare'))} copied={cp} "
                   f"bits={overhead+delta} size={overhead+reserved+delta} delta={delta}")
    for kind in ("irq_item","explicit_irq"):
        for source in (2000001,2000002):
            dest = source if legacy or kind=="explicit_irq" else 1
            before,after = (int(abs(source-d)<=2000000) for d in (1,dest))
            out.append(f"FB_IRQ kind={kind} tol=2000000 source={source} start=1 before={before} "
                       f"copied={dest} asserted=1 after={after}")
    return out


def field_rows(mode,key,fault):
    """Build payloads and comparisons from the ordered scalar fields, without parsing the SV."""
    issue = key if fault else ""
    x12 = mode=="x12"
    width = (12 if x12 else 16) + (8 if issue=="fld-pack" else 0)

    def observe(tx):
        _,wr,address,value,stamp = tx
        compared = (wr,None if issue=="fld-compare" else address,value)
        text = f"tx: {{ write: 'h{wr}  "
        if issue!="fld-print":
            text += f"address: 'h{address:x}  "
        text += f"value: 'h{value:x}  }}"
        fields = [f"{wr}", f"{address:03b}", f"{value:08b}"]
        if issue=="fld-pack":
            fields.append(f"{stamp:08b}")
        # UVM 2020 saves its pack/unpack iterators, then a non-null object marker.
        raw = "".join(fields) if x12 else "".join(w[::-1] for w in [f"{64+width:032b}",f"{64:032b}","1111",*fields])
        return compared,text,raw

    ref = observe(VEC[0])
    out = [f"FLD_BEGIN ns=0 case={key} fault={int(fault)}", *probes(mode),
           "FLD_BASE ns=0 write=1 addr=2 value=a5 stamp=11", "FLD_PRINT ns=0 n=0 text="+ref[1]]
    totals = [0,0,0]
    errors = []
    for n,tx in enumerate(VEC,1):
        edit,wr,addr,val,stamp = tx
        cur=observe(tx)
        eq=[int(x==y) for x,y in zip(ref,cur)]
        want=int((wr,addr,val)==(1,2,0xa5))
        got=eq[SCENES.index(key)]
        if want!=got:
            errors.append(n)
        totals=[a+b for a,b in zip(totals,eq)]
        out.extend((f"FLD_INPUT ns={n} n={n} edit={edit} write={wr} addr={addr} value={val:02x} stamp={stamp:02x}",
                    f"FLD_PRINT ns={n} n={n} text={cur[1]}",
                    f"FLD_VIEW ns={n} n={n} equal={eq[0]} text_equal={eq[1]} packed_equal={eq[2]} bits={width} stream={cur[2]}",
                    f"FLD_CHECK ns={n} n={n} want={want} got={got} bad={int(want!=got)}"))
    check(errors==([2 if key=="fld-pack" else 3] if fault else []),"Fault model")
    out.append(f"RESULT rows=5 equal={totals[0]} text_equal={totals[1]} packed_equal={totals[2]} bits={width} "
               f"mismatches={len(errors)} first={errors[0] if errors else 0} end_ns=5")
    return out


def reporting(lines,mode,key,fault):
    from collections import Counter
    warns = [] if mode=="x12" else ["UVM/FIELDS/NO_FLAG"]*2
    if mode.startswith("a31"):
        warns[:0]=["NO_DPI_USED","NO_VISIT_CHECK"]
    records=[]
    for row in lines:
        if not row.startswith(("UVM_WARNING","UVM_ERROR","UVM_FATAL","UVM_INFO")):
            continue
        if re.fullmatch(r"UVM_\w+ : +[0-9]+",row):
            continue
        m=re.match(r"UVM_(WARNING|ERROR|FATAL|INFO) (?:\S+ )?@ (0|5000): (?:reporter|uvm_test_top) \[(\S+)\]",row)
        check(m,"Malformed UVM row: "+row[:120])
        records.append((*m.groups(),row))
    summary=[re.fullmatch(r"UVM_(INFO|WARNING|ERROR|FATAL) : +([0-9]+)",line) for line in lines]
    check([r[2] for r in records].count("UVM/REPORT/SERVER")==1 and
          records[-1][:3]==("INFO","5000","UVM/REPORT/SERVER"), "Missing summary reporter")
    counts=Counter(r[0] for r in records[:-1])
    check([(m[1],int(m[2])) for m in summary if m] ==
          [(k,counts[k]) for k in ("INFO","WARNING","ERROR","FATAL")],"Report severity counts")
    check(counts["FATAL"]==0 and counts["ERROR"]==fault,"Unexpected error or fatal")
    ids=Counter(r[2] for r in records if r[2]!="UVM/REPORT/SERVER")
    summaries=[re.fullmatch(r"\[(\S+)\] +([0-9]+)",line) for line in lines]
    check(sorted((m[1],int(m[2])) for m in summaries if m)==sorted(ids.items()),"Report ID counts")
    check(ids["RNTST"]==1 and ids["UVM/RELNOTES"]==1 and ids["MISCMP"]>0,"UVM identity")
    check(all(k in {"MISCMP","RNTST","UVM/RELNOTES","UVM/COMP/NAMECHECK","TEST_DONE","FLD_CHECK",*warns} for k in ids),"Unexpected UVM ID")
    check([r[2] for r in records if r[0]=="WARNING"]==warns,"Unexpected warning source")
    check([r[3] for r in records if r[0]=="ERROR"]==
          ([f"UVM_ERROR bridge.sv(159) @ 5000: uvm_test_top [FLD_CHECK] field policy disagrees for {key}"] if fault else []),
          "Wrong comparison failure")
    check([r[3].split(" @")[0] for r in records if r[2]=="UVM/FIELDS/NO_FLAG"]==
          ([] if mode=="x12" else ["UVM_WARNING bridge.sv(40)","UVM_WARNING irq_item.sv(12)"]),"Warning locations")
    for _,_,key_id,line in records:
        if key_id=="UVM/FIELDS/NO_FLAG":
            phrase = ("As UVM_LEGACY_FIELD_MACRO_SEMANTICS is set" if mode=="a31-legacy"
                      else "we will treat it as a NO-OP")
            check(phrase in line,"Wrong field warning mode")


VARGS = "--timing --vpi --assert -Wno-fatal --top-module fixture -Ilib/src -Ilib/src/macros -I."
FILES = "irq_if.sv irq_pkg.svh explicit_pkg.sv bridge.sv"
TOOL = "Verilator 5.052 2026-09-05 rev ea338be98e1e838d3518809ce8899f85a009963c"


def build(log,mode):
    check(log.startswith(header(mode)), "Source fingerprint mismatch")
    rows=log.splitlines()
    check(not re.search(r"(?mi)^(?:%Error|ERROR|FATAL|[^\n]*: (?:fatal )?error:)",log),"Build failure")
    if mode=="x12":
        cmds=["$ xvlog -sv -L uvm -i . "+FILES, "$ xelab -timescale 1ns/1ps -L uvm fixture -s field_bridge -mt 4"]
        check("Vivado Simulator v2023.2" in rows and "Compiling package uvm.uvm_pkg" in rows and
              "Built simulation snapshot field_bridge" in rows, "XSim build markers")
    else:
        defs={"a31":" -DUVM_NO_DPI","a31-readme":" -DUVM_NO_DPI -DUVM_LEGACY_FIELD_SEMANTICS",
              "a31-legacy":" -DUVM_NO_DPI -DUVM_LEGACY_FIELD_MACRO_SEMANTICS","v32":""}[mode]
        dpi=" --exe lib/src/dpi/uvm_dpi.cc" if mode=="v32" else ""
        cmds=["$ verilator --version", "$ g++ --version",
              "$ verilator --binary --build-jobs 4 "+VARGS+defs+
              " -CFLAGS -I../lib/src/dpi --Mdir obj lib/src/uvm_pkg.sv "+FILES+dpi]
        check("UVM_HOME lib "+REVISIONS[mode.split("-")[0]] in rows and TOOL in rows and
              "- V e r i l a t i o n   R e p o r t: "+TOOL in rows and
              "x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0" in rows, "Verilator build markers")
    check([x for x in rows if x.startswith(("$ ","EXIT "))]==[x for cmd in cmds for x in (cmd,"EXIT 0")],
          "Build invocation")
    check(not re.search(r"(?m)^(?:SIM |FB_|FLD_|RESULT|UVM_(?:INFO|ERROR|FATAL|WARNING) )",log),"Misplaced result")


def verify(folder,mode):
    folder=Path(folder)
    if mode in ("a31","v32"):
        lint=(folder/(mode+"-lint.log")).read_text("utf8")
        check(lint.startswith(header(mode)+"$ verilator --lint-only "+VARGS+" lib/src/uvm_pkg.sv fixture.sv\n"),
              "Wrong original fixture")
        check(re.findall(r"(?m)^(?:%Error|EXIT |SIM |FB_|FLD_|RESULT).*",lint)==[
              "%Error: fixture.sv:103:14: Member 'big_endian' not found in class 'uvm_packer'",
              "%Error: Exiting due to 1 error(s)","EXIT 1"] and lint.endswith("EXIT 1\n"),"Wrong original fixture diagnostic")
    text=(folder/(mode+".log")).read_text("utf8")
    pre,*runs=text.split("\nSIM ")
    build(pre,mode)
    check(len(runs)==6 and text.endswith("EXIT 0\n"),"Incomplete suite")
    for i,run in enumerate(runs):
        key,fault=SCENES[i//2],bool(i%2)
        rows=run.splitlines()
        check(rows[0]==key+(" fault" if fault else " normal"),"Wrong run order")
        if mode=="x12":
            cmd="$ xsim field_bridge -R -f test.args -sv_seed 1"
            args="-testplusarg CASE="+key+(" -testplusarg FAULT" if fault else "")
            check("# xsim {field_bridge} "+args+" -autoloadwcfg -runall -sv_seed 1" in rows and
                  "$finish called at time : 5 ns" in run,"XSim command / finish")
            check([line for line in rows if line.startswith("-testplusarg ")]==
                  ["-testplusarg CASE="+key]+(["-testplusarg FAULT"] if fault else []),"XSim args")
        else:
            cmd="$ ./obj/Vfixture +CASE="+key+(" +FAULT" if fault else "")
            check("- Verilator: $finish at 5ns;" in run and "Verilog $finish" in run,"Verilator finish")
        check([x for x in rows if x.startswith(("$ ","EXIT "))]==[cmd,"EXIT 0"] and rows[-1]=="EXIT 0","Run invocation")
        check(rows.count(LIB[mode])==1 and run.count("[RNTST] Running test field_test...")==1 and
              run.count("--- UVM Report Summary ---")==1, "Wrong test or UVM")
        check(not re.search(r"(?m)^(?:%Error|ERROR|FATAL|WATCHDOG|SOURCE |FLAGBRIDGE )",run),"Simulation failed")
        actual=[line for line in rows if line.startswith(("FLD_","FB_","RESULT"))]
        want=field_rows(mode,key,fault)
        check(actual==want, f"{mode} {key}/{int(fault)} data mismatch at "+
              str(next((j for j,(a,b) in enumerate(zip(actual,want)) if a!=b),len(actual))))
        check(rows.index(want[-1])<rows.index("--- UVM Report Summary ---"),"Premature summary")
        reporting(rows,mode,key,fault)
        # V22's original XSim vectors and 1.2 print/packing records must replay byte for byte.
        if mode=="x12":
            orig=ROOT/"labs/fieldlab/logs"/(key+("-fault" if fault else "")+".log")
            check([x for x in orig.read_text("utf8").splitlines() if x.startswith(("FLD_","RESULT"))]==
                  [x for x in actual if not x.startswith("FB_")],"V22 replay diverged")


def audit(folder=BASE/"logs"):
    artifacts=sources()
    for name in ("bridge.sv","explicit_pkg.sv","flags.svh"):
        check((BASE/name).read_bytes()==artifacts[name],"Stale generated source "+name)
    check((BASE/"SPI-LICENSE.txt").read_bytes()==(ROOT/"labs/uvm/spi/LICENSE").read_bytes(),"SPI license")
    check(len(list(core31()))==192,"Accellera source inventory")
    for mode in MODES:
        verify(folder,mode)
    if folder==BASE/"logs":
        expected=["flags.svh","bridge.sv","explicit_pkg.sv"]+[
            "logs/"+k+".log" for k in (*MODES,"a31-lint","v32-lint")]
        digest={k:sha((BASE/k).read_bytes()) for k in expected}
        check(digest==json.loads((BASE/"evidence.json").read_text("utf8")),"Archive hash mismatch")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh",action="store_true")
    args=parser.parse_args()
    audit(BASE/(".runs" if args.fresh else "logs"))
    print("PASS flagbridge: 5 builds, 15 normal + 15 detected, 150 V22 rows, 180 stamp and 120 IRQ records; 2 original lint rejections.")
