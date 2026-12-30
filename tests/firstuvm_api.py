"""Audit the RAM UVM assembly API on a temporary loopback server. Add --live to run four XSim snapshots."""
import argparse
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
LAB = ROOT/"labs/firstuvm"
RAM = ROOT/"labs/peripheral/vendor/ram/rtl/simple_dual_port_ram.sv"
COMMIT = "d5a1ee7f30d06dfbb910a0aea5444253d8471245"
RAW_SHA = "782356e75f0ec6aa3ef43ec052f0a7868310ecc6fbd78e41c652f434247ae2c1"
MODES = ("normal","unwired","early","drop")
FAULTS = {
    "unwired": ("MISSING_LINK",175,"missing scoreboard traffic"),
    "early": ("READ_MISMATCH",177,"observed data differs"),
    "drop": ("MISSING_SAMPLE",173,"incomplete observation"),
}
# Driven controls and independent expected post-/pre-write data in sampling order.
VECTORS = [
    ("we=1 wa=1 wd=3c ra=1",1,"3c","xx"),
    ("we=1 wa=6 wd=a5 ra=1",1,"3c","3c"),
    ("we=1 wa=1 wd=c3 ra=1",1,"c3","3c"),
    ("we=0 wa=0 wd=00 ra=6",6,"a5","a5"),
]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
import server


def expected(mode):
    """Predict each line using a timing table. Do not call the runner or its oracle."""
    assert mode in MODES
    lines=[f"LAB_START ns=0 mode={mode}","LAB_BUILD ns=0 path=uvm_test_top.env children=4",
           f"LAB_LINK ns=0 driver=1 monitor={int(mode!='unwired')}","LAB_RAISE ns=0"]
    for i,(control,ra,new,old) in enumerate(VECTORS,1):
        lines.append(f"LAB_DRIVE ns={10*i} n={i} {control}")
        if i==4:
            lines.append("LAB_SEQ_END ns=40 sent=4 samples=3")
            if mode=="drop":
                break
        lines.append(f"LAB_PIN ns={10*i+6} ra={ra} rd={new}")
        sampled=old if mode=="early" else new
        lines.append(f"LAB_MON ns={10*i+7} n={i} ra={ra} rd={sampled}")
        if mode!="unwired":
            lines.append(f"LAB_COMPARE ns={10*i+7} n={i} want={new} got={sampled} bad={int(sampled!=new)}")
    end=40 if mode=="drop" else 47
    samples=3 if mode=="drop" else 4
    compared=0 if mode=="unwired" else samples
    errors=2 if mode=="early" else 0
    lines.extend([f"LAB_DROP ns={end} samples={samples}",
                  f"RESULT case={mode} sent=4 samples={samples} compared={compared} errors={errors} end_ns={end}"])
    if mode=="normal":
        summary=f"PASS {mode} {lines[-1]}"
    else:
        code,row,detail=FAULTS[mode]
        summary=f"DETECTED {mode} {code} {lines[-1]}"
        lines.append(f"UVM_ERROR classroom.sv({row}) @ {end*1000}: uvm_test_top [{code}] {detail}")
    return lines,summary


def get(port,path="/api/library",*,data=None,status=200,mime="application/json",origin=True):
    host=f"127.0.0.1:{port}"
    http=HTTPConnection("127.0.0.1",port,timeout=420)
    try:
        if data is None:
            http.request("GET",path)
        else:
            body=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
            headers={"Content-Type":mime}
            if origin:
                headers["Origin"]="http://"+host
            http.request("POST",path,body=body,headers=headers)
        reply=http.getresponse()
        response=json.loads(reply.read())
        assert reply.status==status,(path,status,reply.status,data,response)
        assert reply.getheader("Cache-Control")=="no-store"
        return response
    finally:
        http.close()


def getfile(port,key,path,sha):
    assert re.fullmatch("[a-f0-9]{24}",key)
    response=get(port,"/api/text/"+key)
    assert set(response)=={"text"}
    text=response["text"]
    assert text==path.read_text(encoding="utf8")
    assert sha256(text.encode("utf8")).hexdigest()==sha,(key,path,sha)
    return text


def catalog(port,srv):
    library=get(port)
    assembly=library["assembly"]
    local=json.loads((LAB/"manifest.json").read_bytes())
    receipts=json.loads((LAB/"evidence.json").read_bytes())
    assert {k:v for k,v in local.items() if k!="cases"}=={k:assembly[k] for k in local if k!="cases"}
    assert assembly["version"]==receipts["manifest.json"]==sha256((LAB/"manifest.json").read_bytes()).hexdigest()
    assert assembly["project"]=="ram" and assembly["commit"]==COMMIT
    ram,=[r for r in library["projects"] if r["id"]=="ram"]
    assert ram["commit"]==COMMIT
    assert (ROOT/assembly["rtl"]).resolve()==RAM.resolve()
    assert sha256(RAM.read_bytes()).hexdigest()==RAW_SHA
    rtl_key,=[f["key"] for f in ram["files"] if f["path"]=="vendor/ram/rtl/simple_dual_port_ram.sv"]
    original=getfile(port,rtl_key,RAM,RAW_SHA)
    assert "memory[write_address] <= write_data;" in original
    source=LAB/assembly["source"]
    assert source==LAB/"src/classroom.sv" and assembly["sha"]==receipts[local["source"]]
    classroom=getfile(port,assembly["sourceKey"],source,assembly["sha"]).splitlines()
    assert [c["id"] for c in assembly["components"]]==[
        "interface","item","sequence","driver","monitor","scoreboard","env","test","top"]
    for part in assembly["components"]:
        first,last=part["line"],part["end"]
        kind={"interface":"interface","top":"module"}.get(part["id"],"class")
        assert 1<=first<last<=len(classroom)
        assert classroom[first-1].strip().startswith(kind+" "+part["name"])
        assert classroom[last-1].strip()=="end"+kind
    assert [case["id"] for case in assembly["cases"]]==list(MODES)
    assert len(local["cases"])==4
    logs={}
    keys=[rtl_key,assembly["sourceKey"]]
    for row,stored in zip(assembly["cases"],local["cases"]):
        mode=row["id"]
        assert {k:row[k] for k in stored}==stored
        assert row["log"]==f"logs/{mode}.log"
        assert row["sha"]==receipts[row["log"]]
        path=LAB/row["log"]
        keys.append(row["key"])
        text=getfile(port,row["key"],path,row["sha"])
        logs[mode]=text
        assert srv.course_files[row["key"]]==path.resolve()
        assert text.splitlines()[:2]==[
            f"SOURCE {assembly['source']} SHA256 {assembly['sha']}",
            f"SOURCE {assembly['rtl']} SHA256 {RAW_SHA}"]
        assert f"-testplusarg CASE={mode}\n" in text and "\nUVM-1.2\n" in text
        rows,_=expected(mode)
        assert [s for s in text.splitlines() if s.startswith(("LAB_","RESULT ","UVM_ERROR classroom.sv"))]==rows
        assert row["focus"] in text and row["result"] in rows
        assert row["code"]==(FAULTS[mode][0] if mode in FAULTS else "")
        assert f"UVM_ERROR :    {int(mode in FAULTS)}\n" in text
        assert text.count("\nEXIT 0\n")==3
    assert len(set(keys))==6
    assert len(assembly["steps"])==12
    for item in assembly["steps"]:
        assert 1<=item["line"]<=item["end"]<=len(classroom)
        assert item["anchor"] in logs["normal"]
    for key in ("logs/normal.log","unknown-assembly","classroom.sv"):
        assert get(port,"/api/text/"+key,status=404)=={}
    print("PASS RAM source commit, classroom and four logs, six /api/text files, 9 spans, 12 anchors",flush=True)
    return logs


def body(mode="normal",fault=False):
    return {"id":"firstuvm-"+mode,"fault":fault}


def rejected(port):
    malformed=[body(m,True) for m in MODES]
    malformed+=[body(m) for m in ("","bogus","NORMAL","all","normal/early","normal--record",
                                    "../drop","early.sv","@normal","normal ","drop\n","--help")]
    malformed+=[body(fault=v) for v in ("false",0,1,None,{},[])]
    malformed+=[{"id":v,"fault":False} for v in (0,False,{},[],None)]
    malformed+=[{},[],{"id":"firstuvm-normal"},{"fault":False},
                {**body(),"code":"unused"},{**body(),"commit":"0"*40},
                b'{"id":"firstuvm-drop","fault":true,"fault":false}',
                b'{"id":"firstuvm-unwired","id":"firstuvm-normal","fault":false}',
                b"null",b"{",b" "*513]
    # Default execution must not start a simulator, even in a failing implementation.
    with patch.object(server.subprocess,"run",side_effect=RuntimeError("Unexpected launcher")) as launch:
        for request in malformed:
            response=get(port,"/api/run",data=request,status=400)
            assert "error" in response and "output" not in response,request
        assert get(port,"/api/run",data=body(),origin=False,status=403)=={}
        assert get(port,"/api/run",data=body(),mime="text/plain",status=404)=={}
        with server.LOCK:
            assert "error" in get(port,"/api/run",data=body(),status=409)
        for mode in MODES:
            try:
                server.rerun("firstuvm-"+mode,False,expected_commit="0"*40)
            except (RuntimeError,ValueError) as err:
                assert str(err)!="Unexpected launcher"
            else:
                raise AssertionError("Unexpected version accepted "+mode)
        launch.assert_not_called()
    print(f"PASS {len(malformed)} malformed requests, origin, MIME, busy lock, stale binding and no simulator calls",flush=True)


def live(port,logs):
    for mode in MODES:
        start=time.monotonic()
        out=get(port,"/api/run",data=body(mode))["output"]
        lines=out.splitlines()
        expected_lines,summary=expected(mode)
        assert lines==expected_lines+[summary],(mode,out)
        assert all(record in logs[mode].splitlines() for record in lines[:-1])
        assert (lines[-1].startswith("DETECTED "))==(mode!="normal")
        assert len([l for l in lines if l.startswith("UVM_ERROR ")])==int(mode!="normal")
        print(f"PASS live firstuvm-{mode} in {time.monotonic()-start:.1f}s | {summary}",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Build and run each reviewed case separately.")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Python assertions required.")
    with tempfile.TemporaryDirectory(prefix="ic-firstuvm-") as scratch, server.make_server(0,Path(scratch)/"records") as srv:
        srv.RequestHandlerClass=type("QuietApp",(srv.RequestHandlerClass,),{"log_message":lambda *a:None})
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            logs=catalog(srv.server_port,srv)
            rejected(srv.server_port)
            if args.live:
                live(srv.server_port,logs)
                assert logs==catalog(srv.server_port,srv),"Archive unexpectedly rewritten"
            assert not srv.batches.history() and not server.LOCK.locked()
        finally:
            srv.shutdown()
            thread.join(timeout=5)
    print("PASS isolated firstuvm HTTP API"+(" and four separate XSim reruns" if args.live else " (no simulations)"),flush=True)


if __name__=="__main__":
    main()
