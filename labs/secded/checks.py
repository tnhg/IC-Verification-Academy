"""One strict transcript per run. Accept only the two reviewed upstream diagnostics."""
from datetime import datetime,timedelta
import json
from pathlib import Path
import re
from model import check,sha,sweep,trace

ROOT=Path(__file__).resolve().parent
VENDOR=ROOT/"vendor/secded"
RTL="rtl/secded_sram.sv"
META=json.loads((ROOT/"source.json").read_bytes())
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
YOSYS="Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)"
WARNING="""warning: Some design elements have no explicit time unit and/or
       : time precision. This may cause confusing timing results.
       : Affected design elements are:
       :   -- module secded_sram declared here: rtl/secded_sram.sv:1""".splitlines()
TEST=["mkdir -p build","iverilog -g2012 -Wall -s tb_secded_sram -o build/sim rtl/secded_sram.sv tb/tb_secded_sram.sv",
      *WARNING,"vvp build/sim"]
PASS=["PASS: SECDED clean, single data, double data, parity and overall parity faults",
      "tb/tb_secded_sram.sv:57: $finish called at 280000 (1ps)"]
FAIL=["FATAL: tb/tb_secded_sram.sv:37: ECC check failed: a5a51234 corrected=0 fatal=0",
      "       Time: 276000  Scope: tb_secded_sram.check","make: *** [Makefile:7: test] Error 1"]
SYNTH=("mkdir -p build\nyosys -Q -T -l build/synthesis.log -p 'read_verilog -sv rtl/secded_sram.sv; "
       "hierarchy -check -top secded_sram; synth -top secded_sram; stat'\n")
BUILD="iverilog -g2012 -Wall -s {0} -o {0}.vvp rtl/secded_sram.sv {0}.sv"
MEASURE=["SWEEP PASS rows=12496 disabled=12496 addresses=16 reverse_reads=16",
         "sweep.sv:85: $finish called at 375226000 (1ps)"]
VERDICTS=("PASS secded | upstream=1 test, 5 checks | synthesis=3537 cells | sweep=12496 | timeline=20",
          "DETECTED secded | upstream=276ns | timeline tick=13 ns=146 data=a5a51234 corr=0 expected=1")


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="e5f492188f2cff050e085240a43a8bb2518cb2db0fa42b97f4e0c2e630e990b7",
          "Source manifest changed")
    files={}
    for p in VENDOR.rglob("*"):
        check(not p.is_symlink() and VENDOR in p.resolve().parents,"Bad input path")
        if p.is_file():
            files[p.relative_to(VENDOR).as_posix()]=p.read_bytes()
    check(len(files)==12 and {k:sha(v) for k,v in files.items()}==META["files"],"Source tree changed")
    check(b"MIT License" in files["LICENSE"] and b"2026 Sundaram S S" in files["LICENSE"],"License")
    return files


def mutation(raw):
    old=b"fixed = 1; // Overall parity"
    check(raw.count(old)==1,"Ambiguous change")
    changed=raw.replace(old,b"fixed = 0; // Overall parity")
    return changed,"MUTANT OVERALL_FLAG rtl/secded_sram.sv:75 sha256="+sha(changed)


def synthesis(raw):
    text=raw.decode("utf8")
    check(re.findall("(?im)^warning:.*$",text)==[r"Warning: Replacing memory \memory with list of registers. See rtl/secded_sram.sv:92"],
          "Unexpected synthesis warning")
    check(text.count("Found and reported 0 problems.")==2,"Synthesis checks")
    check(re.findall(r"Number of cells:\s*(\d+)",text)==["3537","3537"],"Cell count")
    tail=text.split("4. Printing statistics.")[-1]
    parts=dict(re.findall(r"(?m)^\s+(\$_\w+_)\s+(\d+)$",tail))
    check(len(parts)==13 and sum(map(int,parts.values()))==3537 and parts.get("$_DFFE_PP_")=="624",
          "Cell distribution")
    clean,num=re.subn(rb"/tmp/v24sec-[a-z0-9_]{8}/",b"/tmp/demo/",raw)
    check(num==2 and sha(clean)=="0a9333d84fc61ed42478dd4bff66b2df6394cb0d17d24a794aa750163d47f3e7",
          "Unexpected Yosys report")
    return f"SYNTH PASS cells=3537 register_array=624 problems=0 warnings=1 report_sha256={sha(raw)}"


def packages():
    # The platform already distributes this manifest. Keep the exact version pinned.
    folder=next(p/"labs" for p in ROOT.parents if (p/"labs/apbtimer/packages.json").is_file())
    raw=(folder/"apbtimer/packages.json").read_bytes().replace(b"\r\n",b"\n")
    check(sha(raw)=="f8f8698e5efe6b86097bdcc598cd4ea068a8cadefeb353d6ab998531f381b763",
          "Unexpected package manifest")
    return folder,json.loads(raw)


def validate(folder,raw,fault):
    lines=raw.splitlines()
    check(raw.endswith("\n") and datetime.fromisoformat(lines[1]).utcoffset()==timedelta(0),"UTC timestamp")
    expected=[META["repo"]+" @ "+META["commit"],lines[1],IV,VVP]

    def add(cmd,body,code=0):
        expected.extend(["$ "+cmd,*body,"EXIT "+str(code)])

    if fault:
        expected.append(mutation((VENDOR/RTL).read_bytes())[1])
        add("make test",TEST+FAIL,2)
    else:
        expected.extend("DEB "+k+" "+v["sha256"] for k,v in packages()[1].items())
        add("make test",TEST+PASS)
        add("yosys -V",[YOSYS])
        report=(folder/"synthesis.log").read_bytes()
        add("make synth",SYNTH.splitlines()+["REPORT synthesis.log"])
        expected.append(synthesis(report))
        add(BUILD.format("sweep"),WARNING)
        add("vvp -N sweep.vvp",MEASURE)
        expected.append(sweep((folder/"sweep.log").read_bytes()))
    add(BUILD.format("timeline"),WARNING)
    add("vvp -N timeline.vvp",trace(fault),int(fault))
    for i,(actual,want) in enumerate(zip(lines,expected),1):
        check(actual==want,f"Unexpected transcript line {i}: {actual!r} vs {want!r}")
    check(len(lines)==len(expected),"Extra or missing transcript lines")
    return VERDICTS[int(fault)]
