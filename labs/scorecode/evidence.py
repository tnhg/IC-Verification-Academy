"""Read the fixed XSim evidence and derive the score without trusting SUMMARY."""
import re

if __package__:
    from .vectors import FIELDS, WINDOWS, display
    from .simulator import digest, CMDS, TOOL
else:
    from vectors import FIELDS, WINDOWS, display
    from simulator import digest, CMDS, TOOL


def require(condition, reason):
    if not condition:
        raise RuntimeError("仿真证据不完整，未计分。"+reason)


def check_tools(name,source,log):
    require(type(log) is str and log.endswith("EXIT 0\n"),"运行未正常结束。")
    header=f"LAB {name} SHA256 {digest(source)}"
    calls=[item for cmd in CMDS for item in ("$ "+" ".join(cmd),"EXIT 0")]
    commands=re.findall(r"^(?:LAB|\$ |EXIT).*",log,re.M)
    require(commands==[header,*calls] and log.startswith(header+"\n"),"源码摘要、命令或退出码不一致。")
    require(not re.search(r"(?im)^\s*(?:error|fatal|critical warning|critical error)\s*:",log),
            "存在非预期工具诊断。")
    for line in log.splitlines():
        if re.match(r"^\s*warning\s*:",line,re.I):
            require(line.startswith("WARNING: [XSIM 43-4468]") and
                    "xlnx_uvm_package.sv" in line and "RANDC" in line,"出现未知警告。")
    launch="# xsim {sim} -autoloadwcfg -runall -sv_seed 1"
    stages=[calls[0],"analyzing module classroom",calls[2],"Vivado Simulator v2023.2",
            "Running: "+" ".join(CMDS[1]),"Built simulation snapshot sim",calls[4],
            "xsim v2023.2",launch,
            "UVM-1.2","[RNTST] Running test lab_test...","[UVM/COMP/NAMECHECK] This implementation",
            "PIN 1 5 ","[TEST_DONE] 'run'","SUMMARY ","[UVM/REPORT/SERVER]",
            "--- UVM Report Summary ---","$finish called at time : ","Exiting xsim at "]
    pos=-1
    for token in stages:
        require(log.count(token)==1 and log.index(token)>pos,"工具或 UVM 事件顺序异常。"+token)
        pos=log.index(token)
    require(re.findall(r"^# xsim .*$",log,re.M)==[launch],"启动种子不符。")


def check_finish(name,source,lines,n,end,bad):
    error=int(bool(bad))
    summary=f"SUMMARY {name} checks={n} windows={len(WINDOWS)} mismatches={bad} ns={end}"
    row=next(i for i,s in enumerate(source.splitlines(),1) if 'uvm_error("CONTENT"' in s)
    content=f"UVM_ERROR work.sv({row}) @ {end*1000}: uvm_test_top [CONTENT] Scoreboard observations differ from the contract"
    done=(f"UVM_INFO <uvm>/xlnx_uvm_package.sv(19968) @ {end*1000}: reporter "
          "[TEST_DONE] 'run' phase is ready to proceed to the 'extract' phase")
    tail=[done, summary]
    if error:
        tail.append(content)
    tail += [f"UVM_INFO <uvm>/xlnx_uvm_package.sv(13673) @ {end*1000}: reporter [UVM/REPORT/SERVER]",
             "--- UVM Report Summary ---","","** Report counts by severity",
             "UVM_INFO :    4","UVM_WARNING :    0",f"UVM_ERROR :    {error}","UVM_FATAL :    0",
             "** Report counts by id"]
    if error:
        tail.append("[CONTENT]     1")
    tail+=["[RNTST]     1","[TEST_DONE]     1","[UVM/COMP/NAMECHECK]     1","[UVM/RELNOTES]     1",
           "",f'$finish called at time : {end} ns : File "<uvm>/xlnx_uvm_package.sv" Line 18699',"exit"]
    require(len(lines)==len(tail)+2 and [s.rstrip() for s in lines[:-2]]==tail
            and lines[-2].startswith("INFO: [Common 17-206] Exiting xsim at ") and lines[-1]=="EXIT 0",
            "逐拍差异与报告时间、计数或结束记录不符。")


def observations(checks,pairs):
    # The frame owns the counters. Even an incorrect answer must conserve transactions.
    results=[]
    for check,(pin,line) in zip(checks,pairs):
        n,ns=check["n"],check["ns"]
        require(pin==check["pin"],f"第 {n} 拍输入、时刻或窗口不一致。")
        items=pin.split()
        if items[4]=="1":
            received=compared=wrong=extra=size=0
        require(re.fullmatch(rf"OBS {n} {ns}"+r"(?: (?:0|-1|[1-9][0-9]{0,2})){8}",line),
                f"第 {n} 拍观测时刻或数字格式异常。")
        values=list(map(int,line.split()[3:]))
        a,c,w,u,q,t,s,v=values
        responding=items[10]=="1"
        require(0<=a-received<=1 and c==compared+int(responding and size>0)
                and u==extra+int(responding and size==0) and 0<=w-wrong<=c-compared
                and q==a-c and q>=0,"采样、配对或队列长度不守恒。")
        require((q==0 and t==s==-1) or (q>0 and 0<=t<=3 and 0<=s<=510),"队首或数值超出范围。")
        require((v in (0,1)) if check["closing"] else (v==-1),"收尾位置或判定异常。")
        received,compared,wrong,extra,size=a,c,w,u,q
        actual=display(values)
        results.append(dict(check,actual=actual,ok=actual==check["expected"]))
    return results


def verify(name,source,checks,log):
    check_tools(name,source,log)
    lines=log.splitlines()
    start=next(i for i,s in enumerate(lines) if s.startswith("PIN 1 5 "))
    n=len(checks)
    end=checks[-1]["ns"]
    stop=start+2*n
    require(stop<len(lines) and "[UVM/COMP/NAMECHECK]" in lines[start-1],"采样记录缺失。")
    require(not any(s.lstrip().startswith(("PIN","OBS","SUMMARY","UVM_ERROR","UVM_FATAL",
                                          "UVM_WARNING","[CONTENT]","$finish")) for s in lines[:start]),
            "采样前已有异常事件。")
    require(sum(s.startswith("UVM_INFO ") for s in lines[:start])==3,"启动报告条数不符。")
    results=observations(checks,zip(lines[start:stop:2],lines[start+1:stop:2]))
    wrong=[r["n"] for r in results if not r["ok"]]
    check_finish(name,source,lines[stop:],n,end,len(wrong))
    return dict(id=name,sha=digest(source),tool=TOOL,rows=results,fields=FIELDS,
                passed=n-len(wrong),total=n,first=wrong[0] if wrong else None,
                windows=len(WINDOWS),ns=end,source=source,log=log)
