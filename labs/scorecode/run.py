"""Public scoring functions accept only named requests. The generated work.sv is never an input."""
import argparse
import hashlib
import json

if __package__:
    from .vectors import CASES, FIELDS, HERE, WINDOWS, assemble
    from .simulator import digest, simulate
    from .evidence import verify, require
else:
    from vectors import CASES, FIELDS, HERE, WINDOWS, assemble
    from simulator import digest, simulate
    from evidence import verify, require


ALL = "score-all"
NAMES = (*CASES, ALL)
MODES = ("starter","solution")


def validate(req, keys):
    if type(req) is not dict or set(req) != set(keys):
        raise ValueError("请只填写本次操作需要的题号、方法主体或模式。")


def solve(req):
    validate(req, ("id","code"))
    name = req["id"]
    if type(name) is not str or name not in CASES:
        raise ValueError("请选择单个记分板方法。")
    return assemble(name, {name:req["code"]})


def generate(name, prepared, live):
    source,checks = prepared
    if not live:
        return dict(id=name,sha=digest(source),source=source)
    log,date = simulate(name,source)
    return dict(verify(name,source,checks,log), simulatedAt=date)


def preview(req):
    prepared = solve(req)
    return generate(req["id"],prepared,False)


def judge(req):
    prepared = solve(req)
    return generate(req["id"],prepared,True)


def combined(req):
    validate(req, ("mode","parts"))
    if type(req["mode"]) is not str or req["mode"] not in ("preview","judge"):
        raise ValueError("请选择合并预览或合并实测。")
    return generate(ALL,assemble(ALL,req["parts"]),req["mode"]=="judge")


def catalog():
    rows=[]
    for name,c in CASES.items():
        source,checks=solve(dict(id=name,code=c["solution"]))
        block=source.split("// BEGIN STUDENT")[0].rstrip().splitlines()
        start=next(i for i in reversed(range(len(block))) if "function " in block[i])
        scope="\n".join(s[4:] for s in block[start:])
        rows.append(dict(c,fields=FIELDS,context=scope,total=len(checks),
                         windows=len(WINDOWS),version=digest(source)))
    return rows


def samples(name,mode):
    if type(name) is not str or name not in NAMES or type(mode) is not str or mode not in MODES:
        raise ValueError("归档编号或模式错误。")
    if name!=ALL:
        return {name:CASES[name][mode]}
    # A pair of mistakes can cancel at the output and still violate the queue contract.
    parts = {k:c["solution"] for k,c in CASES.items()}
    if mode=="starter":
        key="score-predict"
        parts[key]=parts[key].replace("push_back","push_front")
        key="score-match"
        parts[key]=parts[key].replace("pop_front","pop_back")
    return parts


def archive(req):
    validate(req, ("id","mode"))
    name,mode=req["id"],req["mode"]
    source,checks=assemble(name,samples(name,mode))
    path=HERE/"logs"/f"{name}.{mode}.log"
    raw=path.read_bytes()
    hashes=json.loads((HERE/"evidence.json").read_bytes())
    require(hashlib.sha256(raw).hexdigest()==hashes.get(path.name),"档案摘要不符。")
    result=verify(name,source,checks,raw.decode("utf-8"))
    require((result["first"] is None)==(mode=="solution"),"示例的判定与实验设计不一致。")
    return dict(result,mode=mode)


def record(name,logs):
    if set(logs)!=set(MODES):
        raise ValueError("只有完成同题两次验证才能更新档案。")
    for mode,log in logs.items():
        source,checks=assemble(name,samples(name,mode))
        r=verify(name,source,checks,log)
        require((r["first"] is None)==(mode=="solution"),"请检查起始代码和参考写法。")
    (HERE/"logs").mkdir(exist_ok=True)
    manifest=HERE/"evidence.json"
    hashes=json.loads(manifest.read_bytes()) if manifest.exists() else {}
    for mode,log in logs.items():
        file=HERE/"logs"/f"{name}.{mode}.log"
        raw=log.encode("utf8")
        file.write_bytes(raw)
        hashes[file.name]=hashlib.sha256(raw).hexdigest()
    manifest.write_bytes((json.dumps(hashes,indent=2,sort_keys=True)+"\n").encode("ascii"))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("id",choices=[*NAMES,"all"])
    p.add_argument("--mode",choices=[*MODES,"both"],default="both")
    p.add_argument("--record",action="store_true")
    args=p.parse_args()
    if args.record and args.mode!="both":
        p.error("更新档案需要同时验证两种写法。")
    for name in NAMES:
        if args.id not in ("all",name):
            continue
        logs={}
        for mode in MODES:
            if args.mode not in ("both",mode):
                continue
            parts=samples(name,mode)
            r=(combined(dict(parts=parts,mode="judge")) if name==ALL else
               judge(dict(id=name,code=parts[name])))
            require((r["first"] is None)==(mode=="solution"),"起始代码应触发反例，参考写法应全部通过。")
            logs[mode]=r["log"]
            print("PASS",name,mode,f"{r['passed']}/{r['total']} first={r['first']}",flush=True)
        if args.record:
            record(name,logs)


if __name__=="__main__":
    main()
