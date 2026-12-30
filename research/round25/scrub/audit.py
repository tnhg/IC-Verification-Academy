"""Offline checks for the maintenance extension. Use only standard-library Python."""
from pathlib import Path
import json
from model import FIRST,ILLEGAL,VERDICTS,require,sha,source,validate

ROOT=Path(__file__).resolve().parent
SIGN={"reject.py","run.py","model.py","controller.sv","tb.sv","matrix.sv","README.md","audit.py"}|{
    "logs/"+name+".log" for name in VERDICTS}


def check_originals():
    meta=source()
    evidence=json.loads((ROOT/"evidence.json").read_bytes())
    require(evidence["repo"]==meta["repo"] and evidence["commit"]==meta["commit"],"Wrong source identity")
    require(set(evidence["files"])==SIGN,"Wrong evidence inventory")
    require({p.name for p in (ROOT/"logs").iterdir()}=={mode+".log" for mode in VERDICTS},"Unexpected logs")
    for name,digest in evidence["files"].items():
        p=ROOT/name
        require(p.is_file() and p.resolve()==p and sha(p.read_bytes())==digest,"Changed "+name)


def audit():
    check_originals()
    traces={}
    for mode,tail in VERDICTS.items():
        raw=(ROOT/"logs"/(mode+".log")).read_text("utf8")
        require(raw.endswith(tail+"\n") and validate(raw[:-len(tail)-1],mode)==tail,mode+" verdict")
        traces[mode]=[line for line in raw.splitlines() if line.startswith("TRACE ")]
    for mode,first in FIRST.items():
        left,right=traces["normal"],traces[mode]
        require(len(right)==ILLEGAL[mode]+2 and left[:first]==right[:first] and left[first]!=right[first],
                mode+" first difference")
    print("OK scrub | original SECDED | normal 42 | blind 7/8/9 | stale 27/28/29 | steal 34/34/35")
    print("OK scrub matrix | 2304 conflict windows | 144 cancelled | 2160 repaired | 11856 double errors blocked")


if __name__=="__main__":
    audit()
