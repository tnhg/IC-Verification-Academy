"""Mutate archived evidence only in memory. Run before copying the bundle or after integration."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from verify import ROOT, TOP, check, cross

EX = ROOT.parent if (ROOT.parent/"src/full-witness.sv").is_file() else TOP/"labs/exercises"
spec = importlib.util.spec_from_file_location("fifo_prediction", EX/"run.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def reject(label, fn):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            fn()
    except (ValueError, AssertionError, StopIteration):
        return 1
    raise AssertionError(f"Accepted damaged log: {label}")


def main():
    count = 0
    exercises = json.loads((EX/"index.json").read_bytes())
    keep = {"full-witness","env-filter","past-valid"}
    selected = [e for e in exercises if e["id"] in keep]
    assert len(selected)==3 and {e["id"] for e in selected}==keep
    for entry in selected:
        source = (EX/entry["log"]).read_text(encoding="utf8")
        module.check(entry,source)
        parts = source.splitlines(keepends=True)
        labels=("SHA256 ","Time: ","BOUND ","WITNESS ","CAUGHT ","PATH ","ENV ","HIST ","RAW_FAIL ","RESULT ","$finish called")
        for i,line in enumerate(parts):
            if line.startswith(labels):
                variants=["",line*2]
                if line.startswith(("BOUND ","WITNESS ","CAUGHT ","PATH ","ENV ","HIST ","RAW_FAIL ")):
                    variants.extend(re.sub(rf"(?<= ){k}=\S+",f"{k}=9",line,1)
                                    for k in re.findall(r" (\w+)=",line))
                if line.startswith("Time: "):
                    variants.extend([re.sub(r"Started: \d+ ns","Started: 1 ns",line),
                                     re.sub(r"Line:\d+","Line:1",line)])
                for altered in variants:
                    assert altered!=line
                    changed="".join(parts[:i]+[altered]+parts[i+1:])
                    count+=reject(entry["id"]+" "+line,lambda:module.check(entry,changed))
    print(f"PASS three XSim exercise archives, {count} damaged lines rejected")
    logs=[(ROOT/p).read_text(encoding="utf8") for p in ("normal.log","fault.log")]
    shared=(TOP/"labs/syncfifo/logs/witness.log").read_text(encoding="utf8")
    cross(shared,logs)
    rejected=0
    for lane,source in enumerate(logs):
        check(lane,source)
        rejected+=reject("swap",lambda:check(lane,logs[1-lane]))
        # Compare the captured XSim and Icarus values directly. A mismatch in any
        # shared state must stop the comparison, even if terminal counts agree.
        for row in source.splitlines():
            if not row.startswith(("PIN ","AFTER ")):
                continue
            for key in (["wr","count","full"] if row.startswith("PIN ") else ["count"]):
                datum=re.search(rf" {key}=(\d)",row)[1]
                altered=row.replace(f" {key}={datum}",f" {key}={int(datum)^1}")
                changed=source.replace(row+"\n",altered+"\n",1)
                assert changed!=source
                pair=logs.copy()
                pair[lane]=changed
                rejected+=reject("pin",lambda:cross(shared,pair))
                rejected+=reject("oracle",lambda:check(lane,changed))
    for cut in ("TRACE n=2 mask=0 t=1 wr=0 pre=0 full=0 after=0\n","RTL BUG_1\n","DONE paths=124 edges=640\n"):
        assert cut in shared
        rejected+=reject("Icarus row",lambda:cross(shared.replace(cut,"",1),logs))
    print(f"PASS XSim and Icarus evidence, {rejected} corruptions or swaps rejected")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    main()
