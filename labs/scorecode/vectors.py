"""Known input windows and an independent, value-based FIFO model."""
from collections import deque
import json
from pathlib import Path
if __package__:
    from .language import compile_body
else:
    from language import compile_body

HERE = Path(__file__).resolve().parent
FRAME = (HERE / "classroom.sv.in").read_text("ascii")
CASES = {c["id"]: c for c in json.loads((HERE / "cases.json").read_bytes())}
FIELDS = ["收请求", "已比较", "比较错", "多余响应", "待配对", "队首标记", "队首和", "收尾"]


def event(tag=0, a=0, b=0, *, gate="111", response=None):
    return gate,tag,a,b,response


def response(tag, value):
    return event(gate="101",response=(tag,value))


def idle():
    return event(gate="101")


# All reply values are prescribed independently of the prediction function.
WINDOWS = [
    ("连续与背压", [
        event(2,1,2,gate="011"), idle(),
        event(1,200,100,gate="110"), event(1,200,100), event(2,9,4),
        event(3,255,255,response=(1,300)), response(2,13), response(3,510)]),
    ("合法零值", [event(0,0,0), response(0,0)]),
    ("仅标记错", [event(1,3,4), response(2,7)]),
    ("仅数值错", [event(3,5,4), response(3,8)]),
    ("缺末笔", [event(0,10,2), event(1,20,4), response(0,12), idle()]),
    ("重复响应", [event(2,1,2), response(2,3), response(2,3)]),
    ("没有成交", [event(0,7,9,gate="110"), idle()]),
    ("响应含未知位", [event(1,1,1), response(1,"00000001x")]),
    ("响应含高阻位", [event(2,255,1), response(2,"z00000000")]),
    ("先有意外响应", [event(1,40,8,response=(1,48)), response(1,48)]),
    ("同值不同标记", [event(1,1,2),event(2,2,1),response(1,3),response(2,3)]),
    ("标记复用", [event(3,15,1),event(3,15,2),response(3,16),response(3,17)]),
    ("未知握手", [event(0,4,4,gate="1x1"),event(1,2,2,gate="11z"),
                  event(2,128,128),response(2,256)]),
    ("一错一对", [event(1,42,1,gate="000"),event(1,42,1,gate="001"),
                 event(1,42,1,gate="010"),event(1,42,1,gate="100"),
                 event(2,7,7),event(0,2,3),response(3,15),response(0,5)]),
    ("只等不回", [event(2,4,1,gate="x11"),event(1,6,3),idle()]),
    ("进出抵消", [event(0,3,1),response(0,4),response(0,4),event(3,8,8),idle()]),
    ("三笔只回两笔", [event(0,7,2),event(1,4,1),event(2,2,4),response(0,9),response(1,5),idle()]),
    ("比较错且有多余", [event(1,1,1),event(3,7,1),response(1,2),response(2,8),response(2,8)]),
    ("高阻与未知控制", [event(0,3,3,gate="z11"),event(1,1,1,gate="1z1"),event(2,2,2,gate="11x"),
                      event(0,1,2,gate="10x"),event(3,6,3),response(3,9)])
]


def display(values):
    result = [str(v) if v != -1 else "-" for v in values]
    result[-1] = {-1:"-", 0:"FAIL", 1:"PASS"}[values[-1]]
    return result


def trials():
    lines,checks = [],[]
    for group,(title,cycles) in enumerate(WINDOWS,1):
        queue = deque()
        accepted = compared = bad = extra = 0
        for i,(gate,tag,a,b,rsp) in enumerate(cycles):
            opening = i==0
            closing = i==len(cycles)-1
            n = len(checks)+1
            ns = 10*n-4
            oid, total = rsp or (0,0)
            bits = total if type(total) is str else f"{total:09b}"
            if rsp:
                if queue:
                    compared += 1
                    expected_tag,expected_sum = queue.popleft()
                    bad += int(oid!=expected_tag or total!=expected_sum)
                else:
                    extra += 1
            if gate=="111":
                accepted += 1
                queue.append((tag,a+b))
            verdict = int(accepted>0 and accepted==compared and bad==0 and extra==0) if closing else -1
            front = queue[0] if queue else (-1,-1)
            values = [accepted,compared,bad,extra,len(queue),*front,verdict]
            stimulus = [group,int(opening),int(closing),*["1'b"+v for v in gate],tag,a,b,int(bool(rsp)),oid,"9'b"+bits]
            lines.append("      tick("+", ".join(map(str,[*stimulus,*values]))+");")
            pin = f"PIN {n} {ns-1} {group} {int(opening)} {int(closing)} {gate} {tag} {a} {b} {int(bool(rsp))} {oid} {bits}"
            note = f"{title} · 第 {i+1} 拍" + (" · 收尾" if closing else "")
            note += f"\n复位释放 / 有效 / 就绪 = {gate}，请求标记 {tag}，{a} + {b}"
            note += f"\n响应标记 {oid}，和 {total}" if rsp else "\n无响应"
            checks.append(dict(n=n,ns=ns,suite=title,closing=closing,input=note,expected=display(values),pin=pin))
    return lines,checks


def assemble(name, parts):
    if type(name) is not str or name not in (*CASES, "score-all"):
        raise ValueError("请选择已有记分板题号。")
    keys = set(CASES) if name == "score-all" else {name}
    if type(parts) is not dict or set(parts) != keys:
        raise ValueError("合并时请提交四个完整方法，单题只提交当前方法。")
    lines,checks = trials()
    result = FRAME.replace("@trials@", "\n".join(lines)).replace("@id@", name)
    for key,row in CASES.items():
        code = compile_body(key,parts.get(key, row["solution"]))
        if key in parts:
            suffix = " "+key if name=="score-all" else ""
            code = "// BEGIN STUDENT"+suffix+"\n"+code+"\n// END STUDENT"+suffix
        result = result.replace("@"+key+"@", "\n".join("      "+s for s in code.splitlines()))
    return result,checks
