"""Compare replay to an independent cycle model and strictly check all upstream targets."""
from datetime import datetime,timedelta
from pathlib import Path
import json
import re
from model import sha,check,sweep,memory,events

ROOT=Path(__file__).resolve().parent
META=json.loads((ROOT/"source.json").read_bytes())
VENDOR=ROOT/"vendor/spislave"
RTL="rtl/spi_slave.v"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
VL="Verilator 5.052 2026-09-05 rev ea338be98e1e838d3518809ce8899f85a009963c"
FILES="rtl/spi_slave.v rtl/spi_regs.v rtl/baby_spi_top.v"
BUILD="iverilog -g2012 -Wall -s {0} -o {0}.vvp {0}.sv "+FILES
COMPILE="iverilog -g2012 -Wall -o build/tb_baby_spi_top.vvp tb/tb_baby_spi_top.v "+FILES
MASTER="vvp -N build/tb_baby_spi_top.vvp"
PASS=["PASS: 144 checks","tb/tb_baby_spi_top.v:227: $finish called at 650220000 (1ps)"]
HEADER=META["repo"]+" @ "+META["commit"]
TAILS={
    "spislave":"PASS spislave | upstream=1 test / 144 checks | lint=clean | sweep=7303 | timeline=845",
    "spislave.fault":"DETECTED spislave | first tick=270 we=1 expected=0 | tick=271 q=52 | readback=52",
    "wave":"PASS wave | GTKWave 3.3.103 | upstream=144 checks repeated | range_ps=0..650220000"
}


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="f0b4b8c9f4de71883f0a8696b202c434f8d26aab2d08f4bfddd92ad469411356","Source manifest changed")
    files={}
    for p in VENDOR.rglob("*"):
        check(not p.is_symlink() and VENDOR in p.resolve().parents,"Bad input path")
        if p.is_file():
            files[p.relative_to(VENDOR).as_posix()]=p.read_bytes()
    check(len(files)==10 and {k:sha(v)for k,v in files.items()}==META["files"],"Changed upstream files")
    check(b"MIT License" in files["LICENSE"] and b"2026 Xhovani Mali" in files["LICENSE"],"License")
    return files


def mutation(data):
    old=b"bit_cnt == FRAME_END - 1'b1"
    check(data.count(old)==1,"Unexpected mutation site")
    changed=data.replace(old,b"bit_cnt == FRAME_END - 2'd2")
    return changed,"MUTANT EARLY_WRITE rtl/spi_slave.v:88 sha256="+sha(changed)


def validate(text,kind):
    lines=text.splitlines()
    fault=kind=="spislave.fault"
    check(text.endswith("\n") and datetime.fromisoformat(lines[1]).utcoffset()==timedelta(0),"Timestamp")
    expected=[HEADER,lines[1],IV,VVP]
    def add(cmd,body,code=0):
        expected.extend(["$ "+cmd,*body,"EXIT "+str(code)])
    if kind=="wave":
        add("make wave",[COMPILE,MASTER+" +wave","VCD info: dumpfile build/tb_baby_spi_top.vcd opened for output.",
            *PASS,"gtkwave build/tb_baby_spi_top.vcd","","GTKWave Analyzer v3.3.103 (w)1999-2019 BSI","",
            "[0] start time.","[650220000] end time.","WINDOW GTKWave - build/tb_baby_spi_top.vcd","Exiting."])
        check(re.fullmatch(r"VCD 2259924 [0-9a-f]{64}",lines[-1]),"Waveform length or digest")
        expected.append(lines[-1])
    else:
        if fault:
            expected.append(mutation((VENDOR/RTL).read_bytes())[1])
        else:
            add("verilator --version",[VL])
            add("make sim",[COMPILE,MASTER,*PASS])
            metrics=[s for s in lines if s.startswith("- Verilator: ")]
            check(len(metrics)==2 and metrics[0].startswith("- Verilator: Built from ") and
                  metrics[1].startswith("- Verilator: Walltime "),"Missing Verilator run")
            add("make lint",["verilator --lint-only -Wall --top-module baby_spi_top "+FILES,
                              "- V e r i l a t i o n   R e p o r t: "+VL,*metrics])
            add("make clean",["rm -rf build"])
            add(BUILD.format("sweep"),[])
            add("vvp -N sweep.vvp",[*sweep(),"sweep.sv:111: $finish called at 14482510750 (1ps)"])
        expected.append("MODEL expected.mem sha256="+sha(memory()))
        add(BUILD.format("timeline"),[])
        end=(["FATAL: timeline.sv:57: EARLY_WRITE first=270","       Time: 8450000  Scope: timeline"]
             if fault else ["TIMELINE PASS","timeline.sv:59: $finish called at 8450000 (1ps)"])
        add("vvp -N timeline.vvp",[*events(fault),*end],int(fault))
    if lines!=expected:
        from itertools import zip_longest
        for i,(a,b) in enumerate(zip_longest(lines,expected),1):
            if a!=b:
                raise ValueError(f"Mismatch at line {i}: {a!r} expected {b!r}")
    check(not re.search(r"(?i)\b(error|exception|warning|failure|traceback|failed|timeout)\b",text),"Diagnostic")
    return TAILS[kind]
