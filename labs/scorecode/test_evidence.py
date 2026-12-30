"""No simulator is started. Exercise the public API, input boundaries, and raw XSim transcripts."""
import hashlib
from unittest.mock import patch

if __package__:
    from . import run
    from .language import compile_body
else:
    import run
    from language import compile_body

GOOD={k:c["solution"] for k,c in run.CASES.items()}
ALT={
    "score-fire":"return ready === 1'b1 && (valid && rst_n);",
    "score-predict":"pred = new(); pred.sum = {1'b0,t.b} + {1'b0,t.a}; pred.tag = t.tag; pending.push_back(pred);",
    "score-match":"want = pending.pop_front(); return got.tag == want.tag && got.sum == want.sum;",
    "score-close":"return accepted == compared && compared != 0 && unexpected == 0 && mismatches == 0;"
}
PARTIAL={**GOOD,"score-close":"return compared > mismatches && unexpected == 0 && pending.size() == 0;"}
REVIEW=[
    ("alternative",ALT,"69a8047e603cbb530609d6c7928191da34f9a9db178f544bd25b8f64127670c0",None),
    ("partial",PARTIAL,"9005d04cd4222a07e5c87d3be82efdfa031d80178c7ef5a4cdb40dd31142a6fb",49)
]


def check(ok,msg):
    if not ok:
        raise AssertionError(msg)


def rejected(exc,fn,*args):
    try:
        fn(*args)
    except exc as e:
        check(str(e),"拒绝时需要提示。")
        return str(e)
    raise AssertionError("未拒绝异常输入或档案。")


def review():
    for name,parts,sha,first in REVIEW:
        raw=(run.HERE/"review"/("score-all."+name+".log")).read_bytes()
        check(hashlib.sha256(raw).hexdigest()==sha,"额外组合的日志摘要。")
        prepared=run.combined({"mode":"preview","parts":parts})
        check(prepared["source"].count("// BEGIN STUDENT ")==4,"应包含四个方法。")
        with patch.object(run,"simulate",return_value=(raw.decode("utf8"),"offline")) as call:
            result=run.combined({"mode":"judge","parts":parts})
            call.assert_called_once_with("score-all",prepared["source"])
        check(result["sha"]==prepared["sha"] and result["first"]==first
              and result["passed"]==74-int(first is not None),"组合版本或评分。")
        if first:
            row=result["rows"][first-1]
            check(row["expected"]==["2","2","1","0","0","-","-","FAIL"] and
                  row["actual"][-1]=="PASS","一错一对不能放行。")
        else:
            check([r["n"] for r in result["rows"] if r["actual"][-1]=="PASS"]==
                  [8,10,33,37,41,74],"未知位和等价表达式。")
        print("PASS review",name,"first",first,"passed",result["passed"])


def inputs():
    count=0
    fire="score-fire"
    req=dict(id=fire,code=GOOD[fire])
    bundle=dict(parts=GOOD,mode="judge")
    malformed=[None,False,1.5,[],{},""," ","// empty"," " * 641,"return "+"(" * 11+"ready"+")"*11+";",
               "return "+" && ".join(["valid"]*65)+";","return valid;\x00","return valid; //\ud800",
               "return valid；","return $time;","return !ready;","return (ready &&);","return valid = ready;",
               "return ready && 1;","return valid ^ ready;","return valid !== 1'bz;","return ready == 1'b10;",
               "return got.sum;","return rst_n; return ready;", "begin return ready; end",
               "/* block */ return rst_n;", "return ready; endfunction","return ready;\n#1ns;",
               "return ready;\n$finish;",'return ready;\n"string";',"return ready;\n"+chr(96)+"uvm_info",
               "return ready; pending.delete();","return ready; // x\rendfunction"]
    special={
        "score-predict":[GOOD["score-predict"].replace("t.a + t.b","t.a * t.b"),
                         GOOD["score-predict"].replace("pred.sum","pred.tag"),
                         GOOD["score-predict"].replace("new()","new(t)"),
                         GOOD["score-predict"].replace("push_back(pred)","push_back(t)"),
                         GOOD["score-predict"].replace("push_back","delete"),
                         GOOD["score-predict"]+"\npending.push_back(pred);"],
        "score-match":["want = pending[0]; return want.tag === got.tag;",
                       "want = pending.pop_front(); return want.tag === got.sum;",
                       "want = pending.pop_front(); return want.tag === want.tag;",
                       "return want.tag === got.tag;"],
        "score-close":["return pending.size() == 1;","return compared;","return unexpected + mismatches == 0;",
                       "return pending.size() == 0; pending.delete();","return accepted >= 0;"]
    }
    with patch.object(run,"simulate",side_effect=AssertionError("不应启动仿真。")):
        for call in (run.preview,run.judge):
            for data in (None,[],True,{},dict(req,extra=""),dict(id=fire),dict(req,id=None),
                         dict(req,id=[]),dict(req,id="score-all"),dict(req,id="score-fire/../")):
                rejected(ValueError,call,data)
                count+=1
            for code in malformed:
                rejected(ValueError,call,dict(req,code=code))
                count+=1
            for key,codes in special.items():
                for code in codes:
                    rejected(ValueError,call,dict(id=key,code=code))
                    count+=1
        for mode in ("preview","judge"):
            for parts in (None,[],1,{},dict(GOOD,extra=""),dict(GOOD,code=""),{fire:GOOD[fire]}):
                rejected(ValueError,run.combined,dict(mode=mode,parts=parts))
                count+=1
            for key in GOOD:
                for invalid in (None,[],{},""," " * 641,GOOD[key]+" endfunction",GOOD[key]+" // \x00"):
                    rejected(ValueError,run.combined,dict(mode=mode,parts={**GOOD,key:invalid}))
                    count+=1
                rejected(ValueError,run.combined,dict(mode=mode,parts={k:v for k,v in GOOD.items() if k!=key}))
                count+=1
        for data in (None,[],False,{},dict(parts=GOOD),dict(bundle,id="score-all"),dict(bundle,mode=True),
                     dict(bundle,mode="solution"),dict(bundle,mode=[]),dict(bundle,mode=None)):
            rejected(ValueError,run.combined,data)
            count+=1
        for data in ([],None,{},dict(id=fire,mode=[]),dict(id=[],mode="starter"),
                     dict(id="../",mode="solution"),dict(id=fire,mode="other"),dict(req,mode="starter")):
            rejected(ValueError,run.archive,data)
            count+=1
        for key,code in GOOD.items():
            check(compile_body(key,code)==code,"参考主体必须可规范生成。")
            marked=("// 学员注释 $finish\r\n"+code.replace("\n","\r\n")+"\n// private").ljust(640)
            check(compile_body(key,marked)==code,"注释与空格不应透传。")
            check(run.preview(dict(id=key,code=marked))==run.preview(dict(id=key,code=code)),"单题注释。")
            check(run.combined(dict(mode="preview",parts={**GOOD,key:marked}))==
                  run.combined(dict(mode="preview",parts=GOOD)),"组合注释。")
        err=rejected(ValueError,run.judge,dict(req,code="// direct\r\nreturn $time;"))
        check("第 2 行第 8 列" in err,"CRLF 定位。")
        deep="return "+"("*10+"ready"+")"*10+";"
        check(compile_body(fire,deep)==deep,"合法深度。")
        p=run.combined(dict(mode="preview",parts=GOOD))
        check(p["id"]=="score-all" and p["sha"]==run.digest(p["source"]),"预览摘要。")
        for key in GOOD:
            changed=run.combined(dict(mode="preview",parts={**GOOD,key:ALT[key]}))
            check(changed["sha"]!=p["sha"],key+" 不应回填参考方法。")
            body=changed["source"].split("// BEGIN STUDENT "+key+"\n")[1].split("// END STUDENT "+key)[0]
            check("\n".join(s.strip() for s in body.strip().splitlines())==compile_body(key,ALT[key]),"合并主体。")
    print("PASS input guards",count,"rejections, canonical previews and complete four-part assembly")


def corrupted():
    data=run.archive(dict(id="score-all",mode="starter"))
    log=data["log"]
    name=data["id"]
    source,checks=run.assemble(name,run.samples(name,"starter"))
    row="OBS 5 46 2 0 0 0 2 2 13 -1"
    pin="PIN 5 45 1 0 0 111 2 9 4 0 0 000000000"
    edits=[
        (data["sha"],"0"*64),("$ xvlog","$ xelog"),("EXIT 0","EXIT 1"),("EXIT 0\n",""),
        ("Vivado Simulator v2023.2","Vivado Simulator v2024.1"),
        ("UVM-1.2","UVM-1.1"),(" -sv_seed 1"," -sv_seed 9"),(" -runall -sv_seed 1"," -runall -sv_seed 2"),
        ("Starting static","ERROR: unhandled\nStarting static"),("Completed static","WARNING: new\nCompleted static"),
        ("[RNTST] Running test","[RNTST] wrong test"),("[UVM/COMP/NAMECHECK]","[OTHER]"),
        (pin+"\n",""),(pin,pin+"\n"+pin),(pin,pin.replace("111","110")),(pin," "+pin),
        (row+"\n",""),(row,row+"\n"+row),(row,row.replace("46","45")),
        (row,row.replace("13","511")),(row,row.replace("13","013")),(row,row.replace("13","x")),
        (row,row.replace("13 -1","13 1")),(row,row.replace("2 2 13","1 2 13")),
        (row,row.replace("2 2 13","2 4 13")),(row,row.replace("2 2 13","2 1 300")),
        ("OBS 8 76 3 3 0 0 0 -1 -1 1","OBS 8 76 3 3 0 0 0 0 0 1"),
        ("OBS 8 76 3 3 0 0 0 -1 -1 1","OBS 8 76 3 3 0 0 0 -1 -1 -1"),
        ("mismatches=10","mismatches=0"),("windows=19","windows=18"),("checks=74","checks=73"),
        ("736000: reporter [TEST_DONE]","735000: reporter [TEST_DONE]"),
        ("SUMMARY score-all","SUMMARY score-close"),("UVM_ERROR work.sv(275)","UVM_ERROR work.sv(1)"),
        ("[CONTENT] Scoreboard","[MISSING] Scoreboard"),("UVM_ERROR :    1","UVM_ERROR :    0"),
        ("UVM_INFO :    4","UVM_INFO :    5"),("UVM_WARNING :    0","UVM_WARNING :    1"),
        ("UVM_FATAL :    0","UVM_FATAL :    1"),("[CONTENT]     1","[CONTENT]     0"),
        ("736 ns : File","725 ns : File"),("Exiting xsim at","aborted at")
    ]
    for token,change in edits:
        check(token in log,"缺失待测记录 "+token)
        rejected(RuntimeError,run.verify,name,source,checks,log.replace(token,change,1))
    rejected(RuntimeError,run.verify,name,source,checks,log+"EXIT 0\n")
    rejected(RuntimeError,run.verify,name,source+"\n",checks,log)
    with patch.object(run,"simulate",return_value=(log,"offline")):
        rejected(RuntimeError,run.combined,dict(mode="judge",parts=GOOD))
    with patch.object(run.json,"loads",return_value={}):
        rejected(RuntimeError,run.archive,dict(id=name,mode="starter"))
    print("PASS evidence guards",len(edits)+4,"altered inputs, reports, score summaries and identities rejected")


if __name__=="__main__":
    inputs()
    review()
    corrupted()
