"""After a full run, compare the invariant rows of the two builds byte for byte."""
from hashlib import sha256
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
if (BASE/"labs/flagbridge").is_dir():
    lab=BASE/"labs/flagbridge"
else:
    lab=next(p/"labs/flagbridge" for p in BASE.parents if (p/"labs/flagbridge").is_dir())
sys.dont_write_bytecode=True
sys.path.insert(0,str(lab))
from audit import audit,MODES,check

def extract(folder,name):
    return [line for line in (folder/name).read_text("utf8").splitlines()
            if line.startswith(("FLAGBRIDGE ","SOURCE ","UVM_HOME ","$ ","EXIT ","SIM ","FLD_","FB_","RESULT ",
                                "%Error:","UVM_ERROR ","UVM_WARNING ","UVM_FATAL ","[UVM/FIELDS/NO_FLAG] ","[FLD_CHECK] "))]

if __name__=="__main__":
    audit()
    audit(lab/".runs")
    for mode in (*MODES,"a31-lint","v32-lint"):
        a=extract(lab/"logs", mode+".log")
        b=extract(lab/".runs",mode+".log")
        check(a==b,mode+" repeated observations differ")
        digest=sha256(("\n".join(a)+"\n").encode()).hexdigest()
        print(f"PASS {mode:10} rows={len(a):3d} sha256={digest}")
    print("PASS all paired rows, including compile identity, commands, data observations, warnings and errors")
