"""Compile one learner-authored UVM method and verify the XSim transcript."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

if __package__:
    from .vectors import HERE, CASES, assemble, trials
    from .language import compile_body
else:
    from vectors import HERE, CASES, assemble, trials
    from language import compile_body

CMDS = (("xvlog","-sv","-L","uvm","work.sv"),
        ("xelab","-timescale","1ns/1ps","-mt","4","-L","uvm","classroom","-s","sim"),
        ("xsim","sim","-sv_seed","1","-runall"))
TOOL = "XSim 2023.2 · UVM 1.2"
CONFIG = {
    "write-copy": ["lane","data","last","stamp"],
    "write-keep": ["lane","data","last","stamp"],
    "write-compare": ["match"],
    "write-reply": ["lane","data","last","sequence_id","transaction_id"]
}


def digest(code):
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def solve(req):
    if (type(req) is not dict or set(req)!={"id","code"} or
            type(req["id"]) is not str or req["id"] not in CASES):
        raise ValueError("需要有效的 UVM 题号和方法主体。")
    name=req["id"]
    body=compile_body(name,req["code"])
    source, checks=assemble(name,body)
    return source,checks


def require(condition, reason):
    if not condition:
        raise RuntimeError("仿真证据不完整，未计分。"+reason)


def verify(name,source,checks,log):
    require(log.startswith(f"LAB {name} SHA256 {digest(source)}\n"),"源码摘要不一致。")
    require(re.findall(r"^\$ (.*)$",log,re.M)==[" ".join(c) for c in CMDS],"命令不匹配。")
    for pattern in ("analyzing module classroom","Built simulation snapshot sim","xsim v2023.2",
                    "UVM-1.2","[RNTST] Running test lab_test...","--- UVM Report Summary ---",
                    "Exiting xsim at"):
        require(log.count(pattern)==1,"缺少工具或 UVM 记录 "+pattern)
    require(not re.search(r"(?im)^(?:error|fatal|critical warning):|^WARNING: (?!\[XSIM 43-4468\])",log),
            "存在非预期诊断。")
    require(all("xlnx_uvm_package.sv" in line and "RANDC" in line for line in log.splitlines()
                if line.startswith("WARNING:")),"出现了未知的库警告。")
    observed=[line for line in log.splitlines() if line.startswith("OBS")]
    require(len(observed)==len(checks),"采样次数不符。")
    results=[]
    for check,line in zip(checks,observed):
        prefix=f"OBS {check['n']} {check['ns']} "
        require(line.startswith(prefix),"采样时刻或编号不匹配。")
        values=line[len(prefix):].lower().split(" ")
        require(len(values)==len(CONFIG[name]),"输出宽度异常。")
        for field,value in zip(CONFIG[name],values):
            pattern={"lane":"[0-3]", "data":"[01xz]{8}", "last":"[01xz]", "match":"[01]",
                     "stamp":r"[0-9]{1,10}"}.get(field,r"-?[0-9]{1,10}")
            require(re.fullmatch(pattern,value),"输出字段格式异常。")
            if field=="stamp":
                require(int(value)<2**32,"时间戳超出 32 位无符号范围。")
            elif field in ("sequence_id","transaction_id"):
                require(-2**31<=int(value)<2**31,"编号超出 32 位有符号范围。")
            if field in ("sequence_id","transaction_id","stamp"):
                require(str(int(value))==value,"数字格式不符合仿真输出。")
        results.append(dict(check,actual=values,ok=values==check["expected"]))
    wrong=[r["n"] for r in results if not r["ok"]]
    n=len(results)
    end=checks[-1]["ns"]
    marker=f"SUMMARY {name} checks={n} mismatches={len(wrong)} ns={end}"
    require(re.findall("^SUMMARY.*$",log,re.M)==[marker],"逐项核对与 SV 汇总不一致。")
    require(log.index("Running test lab_test...") < log.index(observed[0]) <= log.index(observed[-1])
            < log.index(marker) < log.index("--- UVM Report Summary ---")
            < log.index("Exiting xsim at"),"仿真事件顺序异常。")
    for level in ("ERROR","WARNING","FATAL"):
        expected=int(level=="ERROR" and bool(wrong))
        require(re.findall(r"^UVM_"+level+r"\s*:\s*(\d+)\s*$",log,re.M)==[str(expected)],
                "UVM 报告数不符。")
    require(re.findall(r"^# xsim .*$",log,re.M)==["# xsim {sim} -autoloadwcfg -runall -sv_seed 1"],
            "启动种子不符。")
    require(re.findall(r"^UVM_INFO .* @ (\d+): reporter \[TEST_DONE\] .*phase$",log,re.M)==[str(end*1000)],
            "结束阶段的时刻不符。")
    for code in ("TEST_DONE","RNTST","CONTENT"):
        expected=[] if code=="CONTENT" and not wrong else ["1"]
        require(re.findall(r"^\["+code+r"\]\s+(\d+)$",log,re.M)==expected,"报告编号不符。")
    issues=re.findall(r"^UVM_(?:FATAL|ERROR|WARNING) (?!\s*:).*$",log,re.M)
    require(len(issues)==int(bool(wrong)) and all(s.startswith('UVM_ERROR ') and s.endswith(" [CONTENT] Observed values differ from the contract")
            and f"@ {end*1000}:" in s for s in issues),"意外的 UVM 报告。")
    require(re.findall(r"^\$finish called at time : (\d+) ns :",log,re.M)==[str(end)],
            "结束时间不符。")
    return dict(id=name,sha=digest(source),tool=TOOL,rows=results,fields=CONFIG[name],
                passed=n-len(wrong),total=n,first=wrong[0] if wrong else None,
                ns=end,source=source,log=log)


def preview(req):
    source,_=solve(req)
    return dict(id=req["id"],sha=digest(source),source=source)


def archive(req):
    if (type(req) is not dict or set(req)!={"id","mode"} or type(req["id"]) is not str or
            req["id"] not in CASES or req["mode"] not in ("starter","solution")):
        raise ValueError("归档编号错误。")
    name,mode=req["id"],req["mode"]
    source,checks=solve({"id":name,"code":CASES[name][mode]})
    path=HERE/"logs"/f"{name}.{mode}.log"
    raw=path.read_bytes()
    hashes=json.loads((HERE/"evidence.json").read_text("utf8"))
    require(hashlib.sha256(raw).hexdigest()==hashes.get(path.name),"档案摘要不符。")
    log=raw.decode("utf-8")
    result=verify(name,source,checks,log)
    require(bool(result["first"])==(mode=="starter"),"归档与题型不一致。")
    return dict(result,mode=mode)


def catalog():
    rows=[]
    for name,c in CASES.items():
        source,checks=solve(dict(id=name,code=c["solution"]))
        block=source.split("// BEGIN STUDENT")[0].rstrip().splitlines()
        start=next(i for i in reversed(range(len(block))) if "function " in block[i])
        scope="\n".join(s[4:] for s in block[start:])
        rows.append(dict(c,fields=CONFIG[name],context=scope,total=len(checks),version=digest(source)))
    return rows


def judge(req):
    source,checks=solve(req)
    name=req["id"]
    folder=HERE/".runs"
    folder.mkdir(exist_ok=True)
    log=f"LAB {name} SHA256 {digest(source)}\n"
    env=os.environ.copy()
    if os.name=="nt":
        env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
    with TemporaryDirectory(prefix="compile-",dir=folder) as tmp:
        (Path(tmp)/"work.sv").write_bytes(source.encode("ascii"))
        for command in CMDS:
            binary=shutil.which(command[0])
            if not binary:
                raise RuntimeError("本机没有找到 "+command[0]+"，请将 Vivado 2023.2 的 bin 目录加入 PATH。")
            proc=subprocess.run([binary,*command[1:]],cwd=tmp,stdin=subprocess.DEVNULL,
                                env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=150)
            text=proc.stdout.decode("utf-8","backslashreplace").replace("\r","")
            log+="\n$ "+" ".join(command)+"\n"+text+"\n"
            if proc.returncode:
                raise RuntimeError(command[0]+" 未正常结束。\n"+text[-1200:])
    (folder/(name+".log")).write_bytes(log.encode("utf8"))
    result=verify(name,source,checks,log)
    result["simulatedAt"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("id",choices=[*CASES,"all"])
    p.add_argument("--mode",choices=["starter","solution","both"],default="both")
    p.add_argument("--record",action="store_true")
    args=p.parse_args()
    for name,c in CASES.items():
        if args.id not in ("all",name):
            continue
        logs={}
        for mode in ("starter","solution"):
            if args.mode not in ("both",mode):
                continue
            r=judge(dict(id=name,code=c[mode]))
            require((r["first"] is None)==(mode=="solution"), "起始代码应触发反例，参考写法应全部通过。")
            logs[mode]=r["log"]
            print("PASS",name,mode, f"{r['passed']}/{r['total']} first={r['first']}",flush=True)
        if args.record:
            if len(logs)!=2:
                raise ValueError("只有完成同题两次验证才能更新档案。")
            (HERE/"logs").mkdir(exist_ok=True)
            manifest=HERE/"evidence.json"
            hashes=json.loads(manifest.read_text("utf8")) if manifest.exists() else {}
            for mode,log in logs.items():
                file=HERE/"logs"/f"{name}.{mode}.log"
                file.write_bytes(log.encode("utf8"))
                hashes[file.name]=hashlib.sha256(file.read_bytes()).hexdigest()
            manifest.write_bytes((json.dumps(hashes,indent=2,sort_keys=True)+"\n").encode("ascii"))


if __name__=="__main__":
    main()
