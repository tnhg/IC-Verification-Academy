"""Independent checks of the vending project's references, files and simulator output."""
from datetime import datetime,timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
BASE=ROOT/"vendor/vending"
META=json.loads((ROOT/"source.json").read_bytes())
MANIFEST="8db13ac98f5b4182413c594cd56ca892833f60888deadbbb77fd8c1638785102"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
HASHES={"sim":"871d930f34957bbf49f5cab7a57bf48820181bf110fe25b03491a6734891a37a",
        "lint":"6794c3c17150e8ec5363710c94df1cca9d496ba7db0402303f7f46964bbde024",
        "clean":"7f40e550cd43e4d699736c1f7f153addef603327ec78b45e7f0011e20af7f208"}
VCD="9438339a50731eb911f4c9469cb0d40802c9abd13215698fcaf520a9d580d8d3"
PRICES=(50,100,150,200,250,300,75,125,45,180,220,310,90,65,135,500)
PROBES=(("amounts",0),("buttons",1),("buttons",2),("buttons",3),("sales",0),("timeline",0))
REASON="DISPENSE_MISSING tick=22 expected=1 actual=0 balance=50 price=50"
SUMMARY="PASS vending | 56 upstream checks | 6 independent probes | 128 transactions"
DETECTED="DETECTED vending | "+REASON


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def sources():
    check(sha256((ROOT/"source.json").read_bytes()).hexdigest()==MANIFEST,"Changed manifest")
    paths={p.relative_to(BASE).as_posix() for p in BASE.rglob("*") if p.is_file()}
    check(paths==set(META["files"]) and len(paths)==12,"Missing or unknown original")
    for name,digest in META["files"].items():
        p=BASE/name
        check(BASE.resolve() in p.resolve().parents and not p.is_symlink(),"Bad path")
        raw=p.read_bytes()
        check(sha256(raw).hexdigest()==digest,"Original changed: "+name)
        yield name,raw


def mutate(original):
    before=b"inserted < price"
    check(original.count(before)==2,"Bad mutation target")
    data=original.replace(before,b"inserted <= price")
    return data,"Temporary RTL: insufficient if balance <= price, sha256="+sha256(data).hexdigest()


def verify_make(target,output):
    check(sha256(output.encode()).hexdigest()==HASHES[target],"Unexpected output from make "+target)
    if target=="sim":
        ids=[int(i) for i in re.findall(r"^PASS \[(\d+)\]",output,re.M)]
        check(len(ids)==len(set(ids))==56 and output.count("=== TEST ")==6 and
              "RESULT: 56 tests, 0 errors\nALL TESTS PASSED" in output and
              not re.search(r"FAIL|warning|FATAL|skip",output,re.I),"Incomplete upstream run")


def verify_wave(data):
    first,date,body=data.split(b"\n",2)
    check(first==b"$date" and re.fullmatch(rb"\t\w{3} \w{3} [ \d]\d \d\d:\d\d:\d\d \d{4}",date),"Invalid VCD date")
    check(sha256(body).hexdigest()==VCD,"VCD declarations, changes or timing mismatch")
    return "VCD body sha256="+VCD


def coins(total):
    count=[]
    for unit in (50,10,5,1):
        n,total=divmod(total,unit)
        count.append(n)
    return count


def sales():
    rows=[]
    cnt=0
    for item,price in enumerate(PRICES):
        stock=0 if item==3 else 5
        retained=0
        additions=(price-1,price if not stock else 1,price+1,price+85,price,
                   price+4 if item else 65550,price-1,price+1)
        for j,extra in enumerate(additions):
            cnt+=sum(coins(extra))
            paid=min(65535,retained+extra)
            before=stock
            if not stock:
                status,retained,refund=2,0,paid
            elif paid>=price:
                stock-=1
                status,retained,refund=0,0,paid-price
            else:
                status,retained,refund=1,paid,0
            record=(item,j,price,before,extra,paid,status,stock,retained,int(status!=1),refund,*coins(refund),f"{refund:05d}")
            rows.append(" ".join(map(str,record)))
    check(cnt==2184 and len(rows)==128,"Incomplete reference")
    return ("\n".join(rows)+"\n").encode()


def buttons(width):
    # Count physical transitions after a stable run, independent of pipeline latency.
    required=(1<<width)+1
    pulses=0
    for word in range(4096):
        stable=run=prior=0
        for k in range(12):
            raw=(word>>k)&1
            run=run+1 if raw==prior else 1
            prior=raw
            if run==required and stable!=raw:
                stable=raw
                pulses+=stable
    n=4096*(15+(1<<width))
    return (f"BUTTONS PASS width={width} masks=4096 clocks={n} pulses={pulses}\n"
            f"buttons.sv:39: $finish called at {(n+4096)*10000+6000} (1ps)\n")


def timeline(fault=False):
    rows=[]
    p50=pc=amount=0
    stock=5
    for t in range(23 if fault else 26):
        rows.append(f"TRACE tick={t} rst_n={int(t>0)} raw1={int(1<=t<=4)} raw50={int(5<=t<=11)} "
                    f"confirm={int(13<=t<=19)} p1=0 p50={p50} pc={pc} balance={amount} stock={stock}")
        amount+=50*p50
        if t==23:
            amount=0
            stock-=1
        p50,pc=int(t==11),int(t==19)
        low=int(fault and t==21)
        sold=int(not fault and t==22)
        rows.append(f"AFTER tick={t} p1=0 p50={p50} pc={pc} balance={amount} price=50 stock={stock} "
                    f"low={low} empty=0 dispense={sold} decr={sold} valid={int(t==23)} change=0")
    if fault:
        rows.extend(["FATAL: timeline.sv:33: "+REASON,"       Time: 236000  Scope: timeline"])
    else:
        rows.extend(["TIMELINE PASS ticks=26 amount=50 price=50 change=0 stock=4",
                     "timeline.sv:42: $finish called at 266000 (1ps)"])
    return "\n".join(rows)+"\n"


def compile_probe(name,width=0):
    files=" ".join(sorted(n for n in META["files"] if n.endswith(".v") and n.startswith("src/")))
    opt=f"-Pbuttons.WIDTH={width} " if width else ""
    return f"iverilog -g2012 -Wall -s {name} {opt}-o test.vvp {files} {name}.sv"


def expected(name,width,fault):
    if name=="buttons":
        return buttons(width)
    if name=="amounts":
        return ("AMOUNTS PASS values=65536 bcd=65536 change=65536\n"
                "amounts.sv:25: $finish called at 65536000 (1ps)\n")
    if name=="sales":
        return ("SALES PASS rows=128 sold=75 low=15 empty=38 coins=2184 clocks=34681\n"
                "sales.sv:133: $finish called at 346826000 (1ps)\n")
    check(name=="timeline","Unknown probe")
    return timeline(fault)


def validation_row(data):
    check(data==sales(),"Sales report mismatch")
    return f"VERIFIED sales.txt rows=128 sha256={sha256(data).hexdigest()}"


def validate(text,fault=False,files=None):
    header,stamp,body=text.split("\n",2)
    check(header==f"{META['repo']} @ {META['commit']}","Bad revision")
    check(datetime.fromisoformat(stamp).utcoffset()==timedelta(0),"Not UTC")

    def consume(value):
        nonlocal body
        check(body.startswith(value),"Expected "+value.strip().splitlines()[0][:76])
        body=body[len(value):]

    def command(line,out="",rc=0):
        consume("\n$ "+line+"\n"+out+f"EXIT {rc}\n")

    consume(IV+"\n"+VVP+"\n")
    if fault:
        _,msg=mutate((BASE/"src/main_controller.v").read_bytes())
        consume(msg+"\n")
    else:
        check(set(files)=={"sales.txt","upstream.vcd.txt"},"Wrong report files")
        for target in HASHES:
            consume("\n$ make "+target+"\n")
            out,body=body.split("EXIT 0\n",1)
            verify_make(target,out)
            if target=="sim":
                consume(verify_wave(files["upstream.vcd.txt"])+"\n")
    for name,width in (PROBES[-1:] if fault else PROBES):
        command(compile_probe(name,width))
        command("vvp -N test.vvp",expected(name,width,fault),int(fault))
        if name=="sales":
            consume(validation_row(files["sales.txt"])+"\n")
    consume((DETECTED if fault else SUMMARY)+"\n")
    check(not body,"Unexpected output")
