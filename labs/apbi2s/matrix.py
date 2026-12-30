"""Check all 475 native Icarus invocations and each single-direction skip condition."""
from collections import Counter
from pathlib import Path
import re
import runpy
from setup_tools import META,VENDOR,check,sources

SIM=VENDOR/"apb_i2s/sim/rtl_sim"

BOTH={"loopback":"loopback needs both paths"}
TX={"tx_formats":"no transmit path","tx_mono":"no transmit path",
    "tx_underrun":"no transmit path","tx_mono_race":"needs a transmit FIFO of two words"}
RX=dict.fromkeys(("dbg_access","rx_formats","rx_timing","rx_mono","rx_stop_mono","rx_overrun"),"no receive path")
FORMATS=[base^edge for base in (2,8,12,18,16,34,50,14) for edge in (0,1,8,9)]
DEFAULTS=dict(TX_EN=1,RX_EN=1,TX_FIFO_AW=5,RX_FIFO_AW=5,ADDRW=7,MDELEG_RST=271,DBG_MASK=8,ASYNC_RST_EN=1)

def read(path):
    return path.read_text(encoding="utf8")

def reason(cfg,test):
    if cfg.get("I2S_TB_TX_EN",1)==0:
        return {**TX,**BOTH}.get(test)
    if cfg.get("I2S_TB_RX_EN",1)==0:
        return {**RX,**BOTH}.get(test)

def config_line(opts):
    parts=[]
    for k,default in DEFAULTS.items():
        v=opts.get("I2S_TB_"+k,default)
        fmt=f"9'h{v:03x}" if k=="MDELEG_RST" else f"4'h{v:x}" if k=="DBG_MASK" else str(v)
        parts.append(k+"="+fmt)
    return "CONFIG: "+" ".join(parts)

def single(raw,label,options,test,sweep,seed=None):
    location=(label,test)
    if sweep:
        check(raw.startswith("CONFIG: "+label+"\n") and raw.splitlines()[2]=="TEST: "+test,location+("header",))
        seed_text=re.findall(r"(?m)^CMD: iverilog -o simv -c .* -DSEED=([0-9]+) -DNODUMP$",raw)
        check(len(seed_text)==1,location+("compile command",))
        seed=int(seed_text[0])
        flags=dict(re.findall(r" -D(I2S_TB_\w+)=(\d+)",raw))
        check(flags=={k:str(v) for k,v in options.items()},location+("options",))
    else:
        check(re.findall(r"(?m)^\| Start simulation:\s+(\w+)$",raw)==[test],location+("entry",))
        requested=re.findall(r"(?m)^ Seed: +(-?\d+)$",raw)
        check(len(requested)==1 and (seed is None or int(requested[0])==seed),location+("seed",))
        seed=int(requested[0])
    check(not re.search(r"(?im)^(?: *ERROR:| *FATAL:|.*SIMULATION FAILED|.*[=:] error:|.*syntax error|.*Traceback)",raw),location+("diagnostic",))
    check(re.findall(r"(?m)^CONFIG: TX_EN=.*$",raw)==[config_line(options)],location+("elaborated config",))
    check(re.findall(r"(?m)^SIMULATION SEED: +(-?\d+)$",raw)==[str(seed)],location+("actual seed",))
    why=reason(options,test)
    status="SKIPPED" if why else "PASSED"
    check(re.findall(r"\|\s+SIMULATION ([A-Z]+)\s+\|",raw)==[status],location+("result",))
    line=576 if why else 552
    check(len(re.findall(r"/tb_apb_i2s\.v:"+str(line)+r": \$finish called at [1-9]\d* \(100ps\)",raw))==1,location+("finish",))
    hits=re.findall(r"(?m)^COVERAGE HIT: (\w+)$",raw)
    check(len(set(hits))==len(hits),location+("duplicated bins",))
    if why:
        check("  ("+why+")\n" in raw and not hits,location+("skip reason",))
    elif test in ("tx_formats","rx_formats"):
        tx=test.startswith("tx")
        aw="I2S_TB_"+("TX" if tx else "RX")+"_FIFO_AW"
        words=min(6,2**options.get(aw,5))
        pattern=(r"^--- FORMAT 0x([0-9a-f]{2})\nPASS:  "+
                 ("TX -- "+str(words)+" frames from frame " if tx else "RX -- "+str(words)+" words checked from stream frame ")+r"\d+$")
        observed=[int(x,16) for x in re.findall(pattern,raw,re.M)]
        check(observed==FORMATS,location+("32 format and polarity checks",observed[:4]))
    return {"cfg":label,"test":test,"seed":seed,"result":"SKIP" if why else "PASS","bins":hits}

def have_exit(text):
    return bool(re.search(r"(?m)^EXIT 0 TIME [\d.]+(?: MAX_CHILD_RSS_KB \d+)?\s*\Z",text))


def spec():
    sources()
    m=runpy.run_path(str(SIM/"bin/sim_configs.py"))
    check(len(m["SIM_CONFIGS"])==13 and len(set(m["MANDATORY_COVER_BINS"]))==48,"Upstream coverage manifest")
    check(len(m["DEFAULT_TESTS"])==25 and set(m["DEFAULT_TESTS"])=={p.stem for p in (SIM/"src").glob("*.v")},"Test files")
    check(len(m["REGRESSION_CONFIGS"])==6,"Upstream regression manifest")
    return m

def split_logs(archive,sweep):
    result={}
    if sweep:
        text=read(archive/"sweep-pairs.log")
        for group in text.split("@@ LOG ")[1:]:
            name,raw=group.split("\n",1)
            label,test=name.split()
            check((label,test) not in result,"Repeated sweep pair")
            result[label,test]=raw
    else:
        text=read(archive/"regression.log")
        label=test=None
        for line in text.splitlines():
            if line.startswith("Config "):
                label=line.split()[1]
            if line.startswith("| Start simulation:"):
                test=line.split()[-1]
                check((label,test) not in result,"Repeated regression pair")
                result[label,test]=""
            if test is not None:
                result[label,test]+=line+"\n"
                if "$finish called at" in line:test=None
    return result

def functionals(archive,sweep):
    m=spec()
    raw=read(archive/("sweep.log" if sweep else "regression.log"))
    check(META["commit"] in raw and "Icarus Verilog version 12.0" in raw and have_exit(raw),"Wrong Icarus identity or exit")
    logs=split_logs(archive,sweep)
    expected={}
    for label,opts,tests in m["SIM_CONFIGS"]:
        if sweep or label in m["REGRESSION_CONFIGS"]:
            for test in tests:
                expected[label,test]=single(logs[label,test],label,opts,test,sweep)
    check(set(expected)==set(logs),"Unexpected tests")
    totals=Counter(r["result"] for r in expected.values())
    check(totals==({"PASS":301,"SKIP":24} if sweep else {"PASS":138,"SKIP":12}),"Wrong totals")
    if sweep:
        pairs=re.findall(r"(?m)^  (\w+)\s+(PASS|SKIP)$",raw)
        check(pairs==[(r["test"],r["result"]) for r in expected.values()],"Status mismatches in sweep")
        check("functional coverage gate -- 48/48 mandatory bins hit" in raw and
              "total: 325    passed: 301    skipped: 24    failed: 0    compile-fail: 0    inconclusive: 0    missing: 0" in raw,"Sweep summary")
        hits={b for r in expected.values() for b in r["bins"]}
        check(hits>=set(m["MANDATORY_COVER_BINS"]),"Missing functional coverage bin")
    else:
        for key,count in (("PASSED",138),("SKIPPED",12),("FAILED",0),("ABORTED",0)):
            check(re.search(r"Number of "+key+r" +tests :\s*"+str(count)+r"\b",raw),"Regression summary "+key)
    return "sweep 301 pass, 24 not applicable, 48/48 bins" if sweep else "regression 138 pass, 12 not applicable"

def lint(archive):
    check(have_exit(read(archive/"lint.log")),"Default lint")
    log=read(archive/"lint-sweep.log")
    labels=runpy.run_path(str(SIM/"bin/rtl_configs.py"))["CONFIGS"]
    check(len(labels)==12 and have_exit(log),"Lint sweep")
    check(re.findall(r"(?m)^  lint (\w+).+ PASS$",log)==[label for label,_ in labels],"Lint labels")
    check("total: 12    passed: 12    failed: 0" in log,"Lint summary")
    return "lint default and 12 parameter sets"


def coverage(archive):
    log=read(archive/"coverage.log")
    cfg=spec()
    exp={label+"__"+test:"SKIP" if reason(opts,test) else "PASS"
         for label,opts,tests in cfg["SIM_CONFIGS"] for test in tests}
    actual=re.findall(r"(?m)^  (\w+__\w+) +(PASS|SKIP|BUILD-FAIL|FAIL/TIMEOUT)$",log)
    check(len(actual)==len(exp)==325 and dict(actual)==exp,"Wrong Verilator outcomes")
    check("ran: 301 passed, 24 skipped (test not applicable), 0 failed, 0 build-fail" in log and
          have_exit(log) and "Verilator 5.052" in log and META["commit"] in log,"Coverage identity or exit")
    check("waived        784 points excluded (130 source locations)" in log and
          "accumulated   line 9/9 100.0%   branch 92/92 100.0%   toggle 9481/9481 100.0%" in log and
          "per-instance  line 139/159 87.4%   branch 794/800 99.2%   toggle 35722/36601 97.6%" in log and
          "STALE WAIVER" not in log,"Unexpected code coverage or stale waiver")
    audit=read(archive/"waiver-lint.log")
    check(len(re.findall(r"(?m)^ok .* matches [1-9]\d* uncovered point\(s\)$",audit))==26 and
          audit.endswith("  all waivers match uncovered points\nEXIT 0\n"),"Waiver audit")
    return "Verilator 301 pass, 24 not applicable, 26 waiver entries verified"

