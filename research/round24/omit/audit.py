"""Offline verification for the omitted field-flag syntax controls."""
from pathlib import Path
import hashlib
import json
import re
import sys

BASE=Path(__file__).resolve().parent

def require(status,reason):
    if not status:
        raise ValueError(reason)

def verify(folder):
    sha=hashlib.sha256((BASE/"field.sv").read_bytes()).hexdigest()
    if folder==BASE/"logs":
        refs={"field.sv":sha}
        refs.update({"logs/"+mode+".log":hashlib.sha256((folder/(mode+".log")).read_bytes()).hexdigest()
                     for mode in ("x12","a31")})
        require(json.loads((BASE/"evidence.json").read_bytes())==refs,"Archive hashes")
    x12,a31=[(folder/(mode+".log")).read_text("utf8") for mode in ("x12","a31")]
    for body in (x12,a31):
        require(body.count("SOURCE field.sv "+sha+"\n")==1 and "run_test" not in body,"Wrong source or run")
    def actions(body):
        return [s for s in body.splitlines() if s.startswith(("$ ","EXIT "))]
    require(actions(x12)==["$ xvlog -sv -L uvm field.sv","EXIT 0","$ xvlog -sv -L uvm -d OMIT field.sv","EXIT 1"],
            "Wrong precompiled invocation")
    before,after=x12.split(" -d OMIT ")
    require("ERROR:" not in before and "[VRFC 10-8522]" in after and "macro 'uvm_field_int' [field.sv:9]" in after,
            "Expected XSim macro arity diagnostic")
    cmd="$ verilator --lint-only --timing -Wno-fatal -DUVM_NO_DPI --top-module gap -I../lib/src"
    suffix=" ../lib/src/uvm_pkg.sv field.sv"
    require(actions(a31)==[cmd+suffix,"EXIT 0",cmd+" -DOMIT"+suffix,"EXIT 0"],"Wrong Verilator invocation")
    require("[field.sv:9]" not in a31 and "%Error" not in a31 and
            "UVM_HOME lib 78c06547a2a0a29b3dc9dcafae62b75b2ff61544\n" in a31,"Wrong library")
    for part,n in zip(a31.split(" -DOMIT "),(11,9)):
        require(re.search(r"(?m)^\s*"+str(n)+r" \|\s+\(\(\(UVM_DEFAULT\)&UVM_COPY\)\)",part),"Macro expansion")

if __name__=="__main__":
    verify(BASE/(".runs" if "--fresh" in sys.argv else "logs"))
    print("PASS field argument controls: both explicit defaults accepted, omission rejected in xvlog and accepted in Verilator lint, zero simulations.")
