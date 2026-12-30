"""Check original CI output, all transactions, and the archived cache probes."""
from datetime import datetime,timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

from model import (CONFIGS,DEMO,SHOW,check,plan,vectors,writes,samples,stats,receipt,trace)

ROOT=Path(__file__).resolve().parent
BASE=ROOT/"vendor/cachewb"
META=json.loads((ROOT/"source.json").read_bytes())
MANIFEST="c2d7c47d081ed37463210ac74c88e42e0e1a4bd244d03dcf4fdebe81d43440b8"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
VLT="Verilator 5.020 2024-01-01 rev (Debian 5.020-1)"
YOS="Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)"
LINT="verilator --lint-only -Wall -Wno-fatal --top-module cache_controller rtl/cache_controller.v"
SYNTH="read_verilog rtl/cache_controller.v; hierarchy -top cache_controller -check; proc; opt -full; memory -nomap; opt -full; stat"
SYNTH_CMD='yosys -p "'+SYNTH+'"'
HASHES={1:"94214019a293a43458ec61fce01d7e889e6c32ef50f14068f55918dc40d278d2",
        2:"1961f9400e7c3d97e5ad9f538d8a7fb016f48cd0130a4392e60089ea4a1b1ac9",
        4:"57f6d09413574a6bc2d6a473ba2303a9320567d10e8b6e35a12d049e5a81f2cc",
        8:"21026dac76c416ca3be698ea800f335efeed3914086ae050f2e9e1deb17d3027",
        LINT:"241c4b3dab53d26d29d3e479f8de7d3af147a8d53257c89a6df31bac38c2689e",
        SYNTH:"22463ad832cecaf0c1e2567a8dd3f1409c720037db4d6aa2c488bf289c86d26a"}
REASON="WRITEBACK_ADDRESS tick=17 expected=00000010 actual=00000030 data=11ad33ef"
SUMMARY="PASS cachewb | 4 upstream configurations | 12 geometry probes | 16 byte masks"
DETECTED="DETECTED cachewb | "+REASON
FAULT_WRITES=b"00000030 11ad33ef\n"


def sources():
    check(sha256((ROOT/"source.json").read_bytes()).hexdigest()==MANIFEST,"Changed manifest")
    paths={p.relative_to(BASE).as_posix() for p in BASE.rglob("*") if p.is_file()}
    check(paths==set(META["files"]) and len(paths)==11,"Missing or unknown original")
    for name,digest in META["files"].items():
        p=BASE/name
        check(BASE.resolve() in p.resolve().parents and not p.is_symlink(),"Bad path")
        raw=p.read_bytes()
        check(sha256(raw).hexdigest()==digest,"Original changed: "+name)
        yield name,raw


def mutate(original):
    old=b"mem_addr <= {victim_tag,"
    check(original.count(old)==1,"Bad mutation target")
    altered=original.replace(old,b"mem_addr <= {req_tag,")
    return altered,"Temporary RTL: writeback victim_tag -> req_tag, sha256="+sha256(altered).hexdigest()


def upstream(ways):
    return (f"iverilog -g2012 -Wall -s tb_cache_controller -Ptb_cache_controller.NUM_WAYS={ways} "
            "-o cache_tb.vvp rtl/cache_controller.v tb/main_memory.sv tb/tb_cache_controller.sv")


def diagnostic(config,original=False):
    w,s,n=config
    warn=f"rtl/cache_controller.v:161: warning: @* is sensitive to all {max(2,w)*s} words in array 'tag_ram'.\n"
    if original:
        warn+=("tb/main_memory.sv:67: warning: @* is sensitive to all 8192 words in array 'mem'.\n"
               "tb/main_memory.sv:91: warning: System task ($fatal) cannot be synthesized in an always_ff process.\n")
    return warn


def original_output(key,out):
    check(sha256(out.encode()).hexdigest()==HASHES[key],"Unexpected CI output: "+str(key))
    if key==LINT:
        check(out.count("%Warning-WIDTHEXPAND:")==9 and out.count("%Warning-UNUSEDSIGNAL:")==1,"Bad lint")
    else:
        check(out.count("-- test ")==10 and "all 4096 test-region words match the reference model" in out and
              out.count("*** PASS ***")==1 and not re.search(r"FAIL|ERROR|Timeout|FATAL|skipped",out,re.I),
              "Incomplete simulation")


def synth_receipt(raw):
    body,tail=raw.decode().split("End of script. ")
    original_hash=sha256(body.encode()).hexdigest()
    check(original_hash==HASHES[SYNTH],"Changed synthesis report")
    check(re.fullmatch(r"Logfile hash: 77d5cb84c3, CPU: user [\d.]+s system [\d.]+s, MEM: [\d.]+ MB peak\n"+
                       re.escape(YOS)+r"\nTime spent: [^\n]+\n",tail),"Unexpected synthesis footer")
    return f"synth.log bytes={len(raw)} sha256={sha256(raw).hexdigest()}\nWarnings: 2 unique messages, 2 total\n"


def compile_probe(config):
    w,s,n=config
    return ("iverilog -g2012 -Wall -DCACHE_ASSERT -s probe "
            f"-Pprobe.WAYS={w} -Pprobe.SETS={s} -Pprobe.WORDS={n} "
            "-o probe.vvp rtl/cache_controller.v probe.sv")


def trials(fault):
    if not fault:
        for cfg in CONFIGS:
            yield cfg,0,plan(cfg),None
        for mask in range(16):
            yield DEMO,1+int(mask==SHOW),plan(DEMO,True,mask),mask
    else:
        yield DEMO,2,plan(DEMO,True),SHOW


def probe_cmd(mode,cycles):
    return f"vvp -N probe.vvp +mode={mode} +count={len(cycles)}"


def expected(mode,cycles,mask,fault):
    if fault:
        return trace(True)+"FATAL: probe.sv:76: "+REASON+"\n       Time: 186000  Scope: probe\n"
    out=trace(False) if mode==2 else ""
    if mode:
        out+="MASK "+samples().decode().splitlines()[mask]+"\n"
    return out+"PROBE PASS "+stats(cycles)+f"\nprobe.sv:90: $finish called at {len(cycles)*10000+6000} (1ps)\n"


def validate(text,fault,files):
    header,stamp,body=text.split("\n",2)
    check(header==f"{META['repo']} @ {META['commit']}","Bad revision")
    check(datetime.fromisoformat(stamp).utcoffset()==timedelta(0),"Not UTC")

    def consume(value):
        nonlocal body
        check(body.startswith(value),"Expected "+value.strip().splitlines()[0][:76])
        body=body[len(value):]

    def command(line,out="",rc=0):
        consume("\n$ "+line+"\n"+out+f"EXIT {rc}\n")

    def ci_command(line,key):
        nonlocal body
        consume("\n$ "+line+"\n")
        out,body=body.split("EXIT 0\n",1)
        original_output(key,out)

    consume(IV+"\n"+VVP+"\n")
    if fault:
        check(set(files)=={"fault-writes.txt"} and files["fault-writes.txt"]==FAULT_WRITES,"Incorrect fault destination")
        _,msg=mutate((BASE/"rtl/cache_controller.v").read_bytes())
        consume(msg+"\n")
    else:
        check(set(files)=={"synth.log","masks.txt","writes.txt"} and files["masks.txt"]==samples(),"Bad reports")
        for cfg in CONFIGS[:4]:
            ways=cfg[0]
            command(upstream(ways),diagnostic(cfg,True))
            ci_command("vvp cache_tb.vvp",ways)
        for group in ("nmea","apbtimer"):
            packages=json.loads((ROOT.parent/group/"packages.json").read_bytes())
            for name,spec in packages.items():
                consume("DEB "+name+" "+spec["sha256"]+"\n")
        command("verilator --version",VLT+"\n")
        ci_command(LINT,LINT)
        command("yosys -V",YOS+"\n")
        command(SYNTH_CMD,synth_receipt(files["synth.log"]))

    prev=None
    rows=[]
    for cfg,mode,cycles,mask in trials(fault):
        if prev!=cfg:
            command(compile_probe(cfg),diagnostic(cfg))
            prev=cfg
        command(probe_cmd(mode,cycles),expected(mode,cycles,mask,fault),int(fault))
        if not fault:
            rows.append(writes(cycles))
            consume(receipt(cfg,cycles)+"\n")
    if fault:
        consume("FAULT WRITE "+FAULT_WRITES.decode()+DETECTED+"\n")
    else:
        check(files["writes.txt"]==b"".join(rows),"Unexpected memory history")
        consume(SUMMARY+"\n")
    check(not body,"Unexpected output")
