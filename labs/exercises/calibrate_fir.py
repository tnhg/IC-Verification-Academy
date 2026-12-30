"""Extra negative controls on temporary testbench copies only."""
import importlib.util
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("suite",ROOT/"run.py")
suite=importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)
require=suite.require
ARCHIVE={
    "fir-floor":"e7d2a5b3bb30373d08b8285445c14e832b0bd202f78a244b1b5745a59b492454",
    "fir-rails":"717129af874e9ae98ad341f7189ed3431ca9825350a9e9dd74b715c5d90339c2",
}
CASES={
    "fir-floor":("shifted=direct >>> 15;", "shifted=direct / 34'sd32768;", "Wrong conversion w=-262143",2),
    "fir-rails":("sat=wide>17'sd32767 ? 16'sh7fff :\n                        wide< -17'sd32768 ? 16'sh8000 : narrow;",
                 "sat=narrow;", "Gain path v=-32768",65),
}


def test(name,work,path):
    before,after,reason,when=CASES[name]
    data=(ROOT/"src"/(name+".sv")).read_bytes()
    require(data.count(before.encode())==1,"Ambiguous replacement")
    changed=data.replace(before.encode(),after.encode())
    (work/"exercise.sv").write_bytes(changed)
    env=dict(os.environ)
    env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
    with path.open("w",encoding="utf8",newline="\n")as f:
        print("TESTBENCH control",name,file=f)
        print("SOURCE",hashlib.sha256(data).hexdigest(),file=f)
        print("CHANGED",hashlib.sha256(changed).hexdigest(),file=f)
        print(suite.fir_rtl(name,work),file=f)
        for cmd in suite.COMMANDS:
            print("$"," ".join(cmd),file=f,flush=True)
            tool=shutil.which(cmd[0])
            require(tool,cmd[0])
            child=subprocess.run([tool,*cmd[1:]],cwd=work,env=env,timeout=90,stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            output=child.stdout.decode("utf8",errors="replace").replace("\r\n","\n")
            print(output,file=f)
            print("EXIT",child.returncode,file=f,flush=True)
            if cmd[0]!="xsim":
                require(child.returncode==0 and not re.search(r"^(?:WARNING|ERROR|FATAL):",output,re.I|re.M),"compile failure")
    verify(name,path)


def verify(name,path):
    before,after,reason,when=CASES[name]
    data=(ROOT/"src"/(name+".sv")).read_bytes()
    require(data.count(before.encode())==1,"Ambiguous pattern")
    changed=data.replace(before.encode(),after.encode())
    marker=b'$fatal(1,"'+reason.split("=")[0].encode()+b'='
    line_no=1+changed[:changed.index(marker)].count(b"\n")
    log=path.read_text("utf8")
    prefix=(f"TESTBENCH control {name}\nSOURCE {hashlib.sha256(data).hexdigest()}\n"
            f"CHANGED {hashlib.sha256(changed).hexdigest()}\n"+suite.fir_rtl(name)+"\n")
    require(log.startswith(prefix),"Origin and modification")
    require(re.findall(r"^\$ (.+)$",log,re.M)==[" ".join(c)for c in suite.COMMANDS] and
            re.findall(r"^EXIT (.*)$",log,re.M)==["0","0","0"],"Commands or exit code")
    require(not re.search(r"^(?:(?:CRITICAL )?WARNING|ERROR):",log,re.M|re.I),"Tool error")
    compiled=["fir_math_default","fir_math(OPT=1)"] if name=="fir-floor" else ["fir4_pipeline"]
    require(re.findall(r"^Compiling module work\.(.+)$",log,re.M)==compiled+["experiment"] and
            log.count("Vivado Simulator v2023.2")==1,"Elaboration")
    require(log.count("Built simulation snapshot sim")==1 and log.count("xsim v2023.2")==1 and
            log.count("run -all\n")==1 and "RESULT " not in log and "SWEEP " not in log and
            log.count("$finish called at time")==1 and f"$finish called at time : {when} ns\nexit\n" in log and
            log.count("Exiting xsim at")==1,"Run completion")
    anchor=suite.fir_expectations(name)[0][0]
    require(f"run -all\n{anchor}\nFatal: {reason}\nTime: {when} ns " in log,"Earliest divergence")
    require(re.findall(r"^Fatal: (.+)$",log,re.M)==[reason] and
            re.search(rf"^Time: {when} ns\b.*Process: /experiment/.*Scope: experiment\b.*exercise\.sv Line: {line_no}$",log,re.M),
            "Failure location")
    print("DETECTED",name,"at",when,"ns",reason,"xsim return code 0, no RESULT",flush=True)


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit",action="store_true")
    args=p.parse_args()
    if args.audit:
        for key in CASES:
            path=ROOT/"controls"/(key+".log")
            require(hashlib.sha256(path.read_bytes()).hexdigest()==ARCHIVE[key],"Changed archive")
            verify(key,path)
    else:
        build=ROOT/".build/controls"
        build.mkdir(parents=True,exist_ok=True)
        for key in CASES:
            with tempfile.TemporaryDirectory(dir=build,prefix=key+"-")as tmp:
                test(key,Path(tmp),build/(key+".log"))
