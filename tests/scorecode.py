"""Exercise the scoreboard endpoints on an isolated port. --live builds all ten examples."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
LAB = ROOT/"labs/scorecode"
API = "/api/scorecode"
PREVIEW, ARCHIVE, COMBINED = (API+"/"+s for s in ("preview","archive","combined"))
ALL = "score-all"
START = {"score-fire": (3,59), "score-predict": (5,51), "score-match": (6,57),
         "score-close": (18,67), ALL: (5,64)}
CLOSE = [8,10,12,14,18,21,23,25,27,29,33,37,41,49,52,57,63,68,74]
GOOD = [8,10,33,37,41,74]
PIN_DIGEST = "b1b7a1a5d35eb47aeb0dd8f5b3373de7176e45dcccc482d1df86a96ad271d1cf"


def request(host,path,data=None,status=200,origin=None):
    conn=HTTPConnection(host,timeout=600)
    try:
        raw=data if isinstance(data,bytes) else json.dumps(data).encode("ascii")
        headers={"Origin":origin or "http://"+host,"Content-Type":"application/json"}
        conn.request("GET" if data is None else "POST",path,None if data is None else raw,headers)
        with conn.getresponse() as resp:
            result=json.load(resp)
            assert resp.status==status,(path,resp.status,result.get("error"))
            assert resp.getheader("Cache-Control")=="no-store"
            return result
    finally:
        conn.close()


def parts(cases,name,mode):
    if name!=ALL:
        return {name:cases[name][mode]}
    bodies={k:v["solution"] for k,v in cases.items()}
    if mode=="starter":
        bodies["score-predict"]=bodies["score-predict"].replace("push_back","push_front")
        bodies["score-match"]=bodies["score-match"].replace("pop_front","pop_back")
    return bodies


def preview(host,name,bodies):
    if name==ALL:
        p=request(host,COMBINED,dict(mode="preview",parts=bodies))
        reversed_parts=dict(reversed(list(bodies.items())))
        assert request(host,COMBINED,dict(mode="preview",parts=reversed_parts))==p
    else:
        p=request(host,PREVIEW,dict(id=name,code=bodies[name]))
    src=p["source"]
    assert set(p)=={"id","source","sha"} and p["id"]==name
    assert sha256(src.encode("ascii")).hexdigest()==p["sha"]
    assert src.count("      tick(")==74 and src.count("// BEGIN STUDENT")==len(bodies)
    assert "mon.cmd_ap.connect(sb.cmd_in);" in src and "mon.rsp_ap.connect(sb.rsp_in);" in src
    for key,code in bodies.items():
        suffix=" "+key if name==ALL else ""
        block=src.split("// BEGIN STUDENT"+suffix+"\n")[1].split("// END STUDENT"+suffix)[0]
        assert "\n".join(s.strip() for s in block.strip().splitlines())==code
    return p


def model(pins,fault):
    """Independent replay. A scratch handle makes all outstanding entries see the newest value."""
    for n,pin in enumerate(pins,1):
        _,tick,ns,group,start,end,gate,tag,a,b,valid,reply,total=pin.split()
        assert (int(tick),int(ns),int(group))==(n,10*n-5,1+sum(k<n for k in CLOSE))
        assert int(start)==(n==1 or n-1 in CLOSE) and int(end)==(n in CLOSE)
        if start=="1":
            q=[]
            accepts=matched=bad=extra=0
        if valid=="1":
            if not q:
                extra+=1
            else:
                want=q.pop(-1 if fault in ("score-match",ALL) else 0)
                matched+=1
                bad+=int((reply,total)!=(want[0],format(want[1],"09b")))
        if gate=="111" or (fault=="score-fire" and gate[:2]=="11"):
            accepts+=1
            entry=(tag,int(a)+int(b))
            q.insert(0 if fault==ALL else len(q),entry)
            if fault=="score-predict":
                q[:]=[entry]*len(q)
        ok=bad==0 if fault=="score-close" else (matched>0 and not q and not bad and not extra)
        yield [accepts,matched,bad,extra,len(q),*(q[0] if q else (-1,-1)),int(ok) if n in CLOSE else -1]


def display(values):
    return [str(i) if i!=-1 else "-" for i in values[:-1]]+[{0:"FAIL",1:"PASS",-1:"-"}[values[-1]]]


def check(name,mode,p,result,since=None):
    assert all(result[k]==v for k,v in p.items())
    log=result["log"]
    assert log.startswith(f"LAB {name} SHA256 {p['sha']}\n") and log.endswith("EXIT 0\n")
    assert log.count("EXIT 0\n")==3 and log.count("UVM-1.2\n")==1
    assert "# xsim {sim} -autoloadwcfg -runall -sv_seed 1\n" in log
    assert (result["windows"],result["total"],result["ns"])==(19,74,736)
    assert result["fields"]==["收请求","已比较","比较错","多余响应","待配对","队首标记","队首和","收尾"]
    pins=re.findall("^PIN .*$",log,re.M)
    assert len(pins)==len(result["rows"])==74
    assert sha256("\n".join(pins).encode("ascii")).hexdigest()==PIN_DIGEST
    actual=model(pins,name if mode=="starter" else None)
    wrong=[]
    trace=[]
    for n,(want,got,row) in enumerate(zip(model(pins,None),actual,result["rows"]),1):
        assert row["pin"]==pins[n-1] and row["n"]==n and row["ns"]==10*n-4
        assert row["expected"]==display(want) and row["actual"]==display(got),row
        assert row["closing"] is (n in CLOSE) and (want[-1]==1)==(n in GOOD)
        assert row["ok"] is (want==got)
        if want!=got:
            wrong.append(n)
        trace.extend([pins[n-1],f"OBS {n} {10*n-4} "+" ".join(map(str,got))])
    assert "\n".join(trace)+"\n" in log and len(re.findall("^OBS ",log,re.M))==74
    expected=START[name] if mode=="starter" else (None,74)
    assert (result["first"],result["passed"])==expected==(wrong[0] if wrong else None,74-len(wrong))
    summary=f"SUMMARY {name} checks=74 windows=19 mismatches={len(wrong)} ns=736"
    assert re.findall("^SUMMARY.*$",log,re.M)==[summary]
    assert log.index(trace[-1])<log.index("[TEST_DONE] 'run'")<log.index(summary)<log.index("--- UVM Report Summary ---")
    assert re.findall(r"^\[CONTENT\]\s+(\d+)$",log,re.M)==(["1"] if wrong else [])
    for level,count in (("INFO",4),("WARNING",0),("ERROR",int(bool(wrong))),("FATAL",0)):
        assert re.findall(rf"^UVM_{level} *: *(\d+)$",log,re.M)==[str(count)]
    assert log.count("@ 736000: uvm_test_top [CONTENT]")==int(bool(wrong))
    assert "$finish called at time : 736 ns" in log
    if since is None:
        assert "simulatedAt" not in result and result["mode"]==mode
        assert log==(LAB/"logs"/f"{name}.{mode}.log").read_bytes().decode("utf8")
    else:
        assert "mode" not in result and datetime.fromisoformat(result["simulatedAt"])>=since
    print("PASS","live" if since else "archive",name,mode,f"{expected[1]}/74 first={expected[0]}",flush=True)


def invalid(host,server,good,whole):
    count=0
    with patch.object(server.scorecode,"simulate",side_effect=AssertionError("unexpected simulation")):
        for path in (API,PREVIEW,COMBINED,ARCHIVE):
            for body in (b"null",b"[]",b"1",b'"str"',b"true"):
                assert "对象" in request(host,path,body,400)["error"]
                count+=1
            for body in (b'{"id":"a","id":"b"}', b'{"parts":{"score-fire":"a","score-fire":"b"}}',
                         b'{"mode":"judge","m\\u006fde":"preview"}'):
                assert "重复" in request(host,path,body,400)["error"]
                count+=1
            for body in (b"",b"{}".ljust(16385 if path==COMBINED else 4097,b" ")):
                assert "长度" in request(host,path,body,400)["error"]
                count+=1
            request(host,path,{},403,origin="http://example.invalid")
            count+=1
        for path in (PREVIEW,API):
            for bad in ({},dict(good,code=None),dict(good,id=ALL),dict(good,extra=True),
                        dict(good,code="return ready; $finish;"),dict(good,code="a"*641)):
                assert request(host,path,bad,400)["error"]
                count+=1
        bodies=whole["parts"]
        for mode in ("preview","judge"):
            changed=dict(bodies)
            a,b=list(changed)[:2]
            changed[a],changed[b]=changed[b],changed[a]
            for parts_bad in (None,[],changed,dict(bodies,extra=""),{**bodies,"score-close":""},
                              *({k:v for k,v in bodies.items() if k!=drop} for drop in bodies)):
                assert request(host,COMBINED,dict(mode=mode,parts=parts_bad),400)["error"]
                count+=1
        for bad in (dict(whole,id=ALL),dict(whole,mode=None),dict(whole,mode="archive")):
            assert request(host,COMBINED,bad,400)["error"]
            count+=1
        for bad in ({"id":"other","mode":"starter"},{"id":ALL,"mode":"live"},dict(good,mode="solution")):
            assert request(host,ARCHIVE,bad,400)["error"]
            count+=1
        with server.LOCK:
            busy(host,good,whole)
        for path,req,size in ((PREVIEW,good,4096),(COMBINED,dict(whole,mode="preview"),16384)):
            raw=json.dumps(req).encode("ascii").ljust(size,b" ")
            assert request(host,path,raw)==request(host,path,req)
        assert request(host,PREVIEW,dict(good,code=("// note\r\n"+good["code"]).ljust(640)))==request(host,PREVIEW,good)
    print("PASS",count,"HTTP rejections, byte limits, canonical previews, busy lock",flush=True)


def busy(host,good,whole):
    assert "正在仿真" in request(host,API,good,409)["error"]
    assert "正在仿真" in request(host,COMBINED,whole,409)["error"]
    assert request(host,COMBINED,dict(whole,mode="preview"))["sha"]
    assert request(host,PREVIEW,good)["sha"]
    assert request(host,ARCHIVE,dict(id=ALL,mode="solution"))["first"] is None


def exercise(server,host,workspace,live):
    meta=request(host,"/api/library")["scorecode"]
    assert [c["id"] for c in meta]==list(START)
    raw=json.loads((LAB/"cases.json").read_bytes())
    assert all(all(c[k]==v for k,v in original.items()) for c,original in zip(meta,raw))
    assert all((c["windows"],c["total"])==(19,74) for c in meta)
    cases={c["id"]:c for c in raw}
    good=dict(id="score-fire",code=cases["score-fire"]["solution"])
    whole=dict(parts=parts(cases,ALL,"solution"),mode="judge")
    invalid(host,server,good,whole)
    jobs=[]
    for item in meta:
        name=item["id"]
        for mode in ("starter","solution"):
            bodies=parts(cases,name,mode)
            p=preview(host,name,bodies)
            if name!=ALL:
                assert (p["sha"]==item["version"])==(mode=="solution")
            payload=dict(id=name,mode=mode)
            check(name,mode,p,request(host,ARCHIVE,payload))
            file=workspace/"logs"/f"{name}.{mode}.log"
            original=file.read_bytes()
            try:
                file.write_bytes(original+b"\n")
                assert "档案摘要" in request(host,ARCHIVE,payload,500)["error"]
            finally:
                file.write_bytes(original)
            jobs.append((name,mode,p,bodies))
    assert not (workspace/".runs").exists()
    print("PASS 10 damaged archive rejections on temporary copies",flush=True)
    if live:
        with ThreadPoolExecutor(max_workers=1) as executor:
            for name,mode,p,bodies in jobs:
                path=COMBINED if name==ALL else API
                req=dict(mode="judge",parts=bodies) if name==ALL else dict(id=name,code=bodies[name])
                since=datetime.now(timezone.utc).replace(microsecond=0)
                pending=executor.submit(request,host,path,req)
                start=time.monotonic()
                while not server.LOCK.locked() and not pending.done() and time.monotonic()-start<10:
                    time.sleep(.02)
                assert server.LOCK.locked()
                busy(host,good,whole)
                result=pending.result()
                check(name,mode,p,result,since)
                assert not server.LOCK.locked() and (workspace/".runs").is_dir()
                assert not list((workspace/".runs").glob("compile-*"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    sys.path.insert(0,str(ROOT))
    import server
    from labs.scorecode import simulator
    with tempfile.TemporaryDirectory(prefix="sc-http-") as tmp, server.make_server(0,Path(tmp)/"history") as srv:
        workspace=Path(tmp)/"score"
        shutil.copytree(LAB/"logs",workspace/"logs")
        shutil.copyfile(LAB/"evidence.json",workspace/"evidence.json")
        with patch.object(server.App,"log_message",lambda *a:None),patch.object(server.scorecode,"HERE",workspace),\
                patch.object(simulator,"HERE",workspace):
            thread=threading.Thread(target=srv.serve_forever,daemon=True)
            thread.start()
            try:
                exercise(server,f"127.0.0.1:{srv.server_port}",workspace,args.live)
            finally:
                srv.shutdown()
                thread.join()


if __name__=="__main__":
    main()
