"""Inputs and external expectations for the UVM method exercises."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = {row["id"]: row for row in json.loads((HERE/"cases.json").read_text("utf-8"))}
FRAME = (HERE/"classroom.sv.in").read_text("ascii")
# Byte lanes and observation time are classroom metadata, independent of UVM IDs.
BEATS = [
    (0, "00000000", "0", 0),
    (0, "00000000", "1", 0),
    (2, "00000000", "0", 0),
    (0, "11110000", "0", 0),
    (0, "00000000", "0", 9),
    (3, "10100101", "1", 12),
    (1, "zzxx0011", "x", 33),
    (2, "01xz1010", "z", 1003)
]
BASE = (1, "00111010", "0", 7)
PAIRS = [
    (BASE, BASE, "所有字段一致"),
    (BASE, (2,*BASE[1:]), "只改 lane"),
    (BASE, (1,"00111011","0",7), "只改 data 的最低位"),
    (BASE, (1,"10111010","0",7), "只改 data 的最高位"),
    (BASE, (1,BASE[1],"1",7), "只改 last"),
    (BASE, (*BASE[:3],88), "只改 stamp"),
    (BEATS[6], BEATS[6], "相同的 X、Z 与包尾 X"),
    ((1,"xxxx0000","1",1),(1,"xxxx0000","1",2), "两个相同的部分未知值"),
    ((1,"zzzz0000","1",1),(1,"xxxx0000","1",1), "X 和 Z 不同"),
    ((0,"11111111","z",1),(0,"11111111","z",1), "两个包尾都是 Z"),
    ((0,"11111111","x",1),(0,"11111111","z",1), "只有包尾 X 和 Z 不同"),
    (BEATS[7], BEATS[0], "多个内容字段不同")
]
STREAM = [(0,"00010001","0",1), (1,"00100010","0",2), (2,"00110011","0",3),
          (0,"01000100","0",4), (1,"01010101","1",5), (0,"10100001","1",6)]
# (sequence_id, transaction_id) are chosen explicitly for the pre-routing check.
REQUESTS = [(0,"00010001","0",3,11), (1,"00010010","1",3,22), (1,"00100001","0",7,11),
            (2,"00100010","1",7,22), (3,"10101010","1",17,98), (1,"11xz0011","x",17,99)]
ORDER = [1, 3, 2, 0, 5, 4]


def args(l, d, e, s):
    return f"2'd{l}, 8'b{d}, 1'b{e}, {s}"


def label(vals):
    return " · ".join(map(str,vals))


def trials(name):
    """Return SV stimuli and independently scored browser data in observation order."""
    out, checks = [], []
    def record(note, t, expected):
        checks.append({"n":len(checks)+1,"input":note,"ns":t,"expected":list(map(str,expected))})
    if name == "write-copy":
        for n,row in enumerate(BEATS,1):
            out += ["#1;", f"a.load_values({args(*row)});","b.load_values(0, 0, 0, 0);",
                    "b.copy(a);","a.load_values(3, 8'hcc, 0, 900);",f"inspect_beat(b, {args(*row)});"]
            record("src   "+label(row),n,row)
    elif name == "write-compare":
        for n,(a,b,reason) in enumerate(PAIRS,1):
            equal = int(a[:3]==b[:3])
            out += ["#1;", f"a.load_values({args(*a)});",f"b.load_values({args(*b)});",
                    f"inspect_match(a.compare(b), 1'b{equal});"]
            record(reason+"\n当前   "+label(a)+"\n对方   "+label(b),n,[equal])
    elif name == "write-keep":
        for row in STREAM:
            out += ["#1;", f"a.load_values({args(*row)});","ap.write(a);"]
        out += ["#1;", "a.load_values(3, 8'hee, 0, 999);",
                'if (sink.history.size() != %d) $fatal(1, "history length");'%len(STREAM)]
        for i,row in enumerate(STREAM):
            out.append(f"inspect_beat(sink.history[{i}], {args(*row)});")
            record(f"第 {i+1} 次广播   "+label(row),len(STREAM)+1,row)
    elif name == "write-reply":
        for n,idx in enumerate(ORDER,1):
            row = REQUESTS[idx]
            l,d,e,seq,txn = row
            out += ["#1;", f"a.load_values({args(l,d,e,n)});",f"a.set_sequence_id({seq});",
                    f"a.set_transaction_id({txn});",'b = new("reply");',"b.load_values(0, 0, 0, 0);",
                    "build_reply(a, b);",f"inspect_reply(b, {args(l,d,e,seq)}, {txn});"]
            record(f"按第 {idx+1} 号请求构造   "+label(row),n,row)
    else:
        raise ValueError(name)
    return out,checks


def assemble(name, body):
    """Only pass a parsed and canonicalized method body to this function."""
    code = FRAME
    for key,row in CASES.items():
        insertion = body if key==name else row["solution"]
        lines = (["// BEGIN STUDENT"]+insertion.splitlines()+["// END STUDENT"]
                 if key==name else insertion.splitlines())
        code = code.replace("@"+key+"@", "\n".join("      "+line for line in lines))
    calls,checks = trials(name)
    return code.replace("@trials@", "\n".join("      "+s for s in calls)).replace("@id@",name),checks
