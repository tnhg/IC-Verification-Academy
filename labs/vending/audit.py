"""Offline, Python-only check of the originals, positive group and targeted failure."""
from hashlib import sha256
import json

from checks import ROOT,META,check,sources,validate

NAMES={"source.json","run.py","checks.py","buttons.sv","sales.sv","amounts.sv","timeline.sv",
       "logs/vending.log","logs/vending.fault.log","logs/sales.txt","logs/upstream.vcd.txt"}


def audit():
    tree=dict(sources())
    check(b"Copyright (c) 2026" in tree["LICENSE"] and b"MIT License" in tree["LICENSE"] and
          b"MIT License" in tree["README.md"],"Missing license")
    check(all(stage in tree["Makefile"] for stage in (b"sim:",b"lint:",b"clean:",b"-g2012 -Wall")),"Incomplete targets")
    row,=json.loads((ROOT/"index.json").read_bytes())
    check(row["id"]=="vending" and all(row[k]==META[k] for k in ("repo","commit","license")) and
          row["command"]=="python labs/vending/run.py vending" and row["passed"]==12 and
          row["log"]=="logs/vending.log","Project metadata")
    files={f["path"] for f in row["files"]}
    check({"logs/vending.fault.log","logs/sales.txt","sales.sv","timeline.sv","buttons.sv"}<=files and
          all(ROOT in (ROOT/f).resolve().parents and (ROOT/f).is_file() for f in files),"Missing learning file")
    manifest=json.loads((ROOT/"evidence.json").read_bytes())
    check(set(manifest)==NAMES,"Evidence inventory")
    for name,digest in manifest.items():
        check(sha256((ROOT/name).read_bytes()).hexdigest()==digest,"Evidence changed: "+name)
    logs=ROOT/"logs"
    table=(logs/"sales.txt").read_bytes()
    validate((logs/"vending.log").read_text("utf-8"),False,
             {"sales.txt":table,"upstream.vcd.txt":(logs/"upstream.vcd.txt").read_bytes()})
    validate((logs/"vending.fault.log").read_text("utf-8"),True)
    counters=[0,0,0]
    for i,line in enumerate(table.decode("ascii").splitlines()):
        sku,j,price,before,added,amount,code,after,balance,valid,change,c50,c10,c5,c1,bcd=map(int,line.split())
        check((sku,j)==divmod(i,8),"Missing row")
        check(before-after==int(code==0) and (code==2)==(before==0),"Inventory")
        check(change==bcd==50*c50+10*c10+5*c5+c1 and valid==int(code!=1),"Change")
        check(balance+change+(price if code==0 else 0)==amount,"Conservation")
        counters[code]+=1
    check(counters==[75,15,38],"Status totals")
    print("OK vending | 12 originals | 56 checks | 6 independent probes | 128 rows | first wrong denial at 21")


if __name__=="__main__":
    audit()
