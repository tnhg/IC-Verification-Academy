"""Check all source bytes, test names, timings, output files and replay samples."""
from datetime import datetime,timedelta
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from model import check,sha,events,memory

ROOT=Path(__file__).resolve().parent
VENDOR=ROOT/"vendor/nec"
META=json.loads((ROOT/"source.json").read_bytes())
RTL="src/project.v"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
PY="Python 3.11.13 pytest 8.4.2 cocotb 2.1.0"
BUILD="iverilog -g2012 -s timeline -o timeline.vvp src/project.v timeline.sv"
NAMES=["test_a_tv_understands_it","test_carrier_is_38khz","test_one_frame_per_press","test_switches_can_change_mid_frame"]
TIMES=[324025000,13012500,158012500,176076000]
VERDICTS={
    "nec":"PASS nec | upstream=4 tests | checked=432054 samples | complete=2 frames | reset_abort=1",
    "nec.fault":"DETECTED nec | first tick=56250 | env=0 expected=1 | mismatches=18000 of 432054",
    "formats":"PASS formats | make -B FST and VCD | same 4 upstream tests in each mode"
}
COMMANDS={"ci":"make","force":"make -B","vcd":"make -B FST="}


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="2a06d0c4d9210b9068ccee6b3fa0b3a22bf43ba4558ad235cd81b56fb083728f",
          "Source manifest changed")
    files={}
    for p in VENDOR.rglob("*"):
        check(not p.is_symlink() and VENDOR in p.resolve().parents,"Bad input path")
        if p.is_file():
            files[p.relative_to(VENDOR).as_posix()]=p.read_bytes()
    check(len(files)==22 and {k:sha(v) for k,v in files.items()}==META["files"],"Source tree changed")
    check(b"Apache License" in files["LICENSE"] and b"Version 2.0" in files["LICENSE"],"License")
    return files


def mutation(raw):
    old=b" ^ bit_count[3];"
    check(raw.count(old)==1,"Unexpected mutation point")
    new=raw.replace(old,b" ^ (bit_count[3] & bit_count[4]);")
    return new,"MUTANT ADDRESS_COPY src/project.v:95 sha256="+sha(new)


def xml_check(data):
    report=ET.fromstring(data)
    suite,=report.findall("testsuite")
    check(suite.get("tests")=="4" and all(suite.get(x)=="0" for x in ("failures","errors","skipped")),
          "Expected four tests without failures, errors or skips")
    check(not report.findall(".//failure") and not report.findall(".//error") and not report.findall(".//skipped"),
          "Unexpected xUnit failure")
    tests=suite.findall("testcase")
    check([t.get("name") for t in tests]==NAMES,"Wrong xUnit cases")
    for t,expected in zip(tests,TIMES):
        props={node.get("name"):node.get("value") for node in t.findall("properties/property")}
        check(t.get("classname")=="test" and props["random_seed"]=="26" and props["sim_time_unit"]=="ns" and
              float(props["sim_time_duration"])==expected,"Incorrect seed or simulation time")


def upstream(raw,folder,label):
    pat=r"(?m)^RTL "+label+r" BEGIN\n(.*?)^RTL "+label+r" END$"
    chunk,=re.findall(pat,raw,re.S)
    marker="VCD" if label=="vcd" else "FST"
    ext=marker.lower()
    commands=(["make clean"] if label=="ci" else [])+[COMMANDS[label],"python -m cocotb_tools.check_results results.xml"]
    check(re.findall(r"(?m)^\$ (.+)$",chunk)==commands,"Wrong upstream commands")
    check(re.findall(r"(?m)^EXIT (.*)$",chunk)==["0"]*len(commands),"Upstream failed")
    check(re.findall(r"cocotb.regression +test\.(\w+) passed",chunk)==NAMES,"Expected all four cases")
    for s in ("TESTS=4 PASS=4 FAIL=0 SKIP=0","Running on Icarus Verilog version 12.0",
              "Initialized cocotb v2.1.0","Seeding Python random module with 26",
              "TV decoded address 0x00, command 0x45","TV decoded address 0x04, command 0x08",
              "TV decoded address 0xA5, command 0xFF","Frame took 108.000 ms","Carrier: 38462 Hz",
              marker+" info: dumpfile tb."+ext+" opened for output."):
        check(chunk.count(s)==1,"Missing or repeated "+s)
    data=(folder/(label+".xml")).read_bytes()
    xml_check(data)
    check(chunk.endswith(f"XML {label}.xml sha256={sha(data)}\n"),"xUnit fingerprint")
    size,=re.findall(r"(?m)^WAVE tb\."+ext+r" bytes=(\d+) sha256=[0-9a-f]{64}$",chunk)
    check(int(size)>(1000000 if label=="vcd" else 10000),"Truncated waveform")


def validate(folder,raw,kind):
    lines=raw.splitlines()
    fault=kind=="nec.fault"
    check(raw.endswith("\n") and datetime.fromisoformat(lines[1]).utcoffset()==timedelta(0),"Timestamp")
    check(lines[:4]==[META["repo"]+" @ "+META["commit"],lines[1],IV,VVP],"Source or simulator")
    if fault:
        check(lines[4]==mutation((VENDOR/RTL).read_bytes())[1],"Mutation")
    else:
        check(lines[4]==PY,"Python environment")
        labels=["ci"] if kind=="nec" else ["force","vcd"]
        check(re.findall(r"(?m)^RTL (\w+) BEGIN$",raw)==labels,"Expected RTL runs")
        for label in labels:
            upstream(raw,folder,label)
    if kind=="formats":
        check(lines[-1]=="RTL vcd END" and lines.count("README copy: only tb.fst -> tb.vcd in test/tb.v")==1,
              "Waveform export")
    else:
        block=lines[5:] if fault else lines[lines.index("RTL ci END")+1:]
        expected=["MODEL expected.mem sha256="+sha(memory()),"$ "+BUILD,"EXIT 0","$ vvp -N timeline.vvp",*events(fault)]
        tail=block[len(expected):]
        check(block[:len(expected)]==expected,"Unexpected timeline, compiler output or sample")
        if fault:
            check(tail==["FATAL: timeline.sv:56: PIN_MISMATCH first=56250 mismatches=18000",
                         "       Time: 216027000000  Scope: timeline","EXIT 1"],"Fault termination")
        else:
            check(tail==["TIMELINE PASS","timeline.sv:58: $finish called at 216027000000 (1ps)","EXIT 0"],"Normal termination")
    if not fault:
        check(not re.search(r"(?i)\b(error|exception|warning|failure|fatal|traceback|failed|timeout)\b",raw),
              "Unexpected diagnostic")
    return VERDICTS[kind]
