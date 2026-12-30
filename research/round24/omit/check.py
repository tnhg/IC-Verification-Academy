"""Compile-only comparison. These commands never elaborate an XSim snapshot or launch UVM."""
from pathlib import Path
import importlib.util
import os
import shutil
import subprocess
import re
import sys
import tempfile

BASE=Path(__file__).resolve().parent
ROOT=next(p for p in BASE.parents if (p/"labs/credit/runtime.py").exists())
LAB=next(p/"labs/flagbridge" for p in BASE.parents if (p/"labs/flagbridge").is_dir())
sys.path.insert(0,str(LAB))
from inputs import core31,check,sha


def invoke(work,env,log,cmd):
    print("$",*cmd,file=log,flush=True)
    proc=subprocess.run([shutil.which(cmd[0],path=env["PATH"]),*cmd[1:]],cwd=work,env=env,stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    s=proc.stdout.decode("utf8","replace").replace("\r","")
    for p in [str(work),work.as_posix()]:
        s=s.replace(p+"/","").replace(p+"\\","")
    s=re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]uvm_macros\.svh',"<uvm>/uvm_macros.svh",s)
    print(s.rstrip(),file=log)
    print("EXIT",proc.returncode,file=log,flush=True)
    return proc.returncode,s


def main():
    linux=os.name!="nt"
    name="a31" if linux else "x12"
    here=BASE/".runs"
    here.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/tmp" if linux else here,prefix="omit-") as tmp:
        work=Path(tmp)
        with (here/(name+".log")).open("w",encoding="utf8",newline="\n") as log:
            if linux:
                tool=ROOT/"labs/credit/runtime.py"
                check(sha(tool.read_bytes())=="fc9a8fa89798868f38dbdeda085b50a13e8548584aeb13ecb9df03205c7879f1","Toolchain helper")
                spec=importlib.util.spec_from_file_location("credit_runtime",tool)
                lib=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(lib)
                env=lib.stage(work,log)
                for rel,content in core31():
                    dest=work/"lib"/rel
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    dest.write_bytes(content)
                env.update(UVM_HOME=str(work/"lib"))
                print("UVM_HOME lib 78c06547a2a0a29b3dc9dcafae62b75b2ff61544",file=log)
            else:
                env=os.environ.copy()
                env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
            data=(BASE/"field.sv").read_bytes()
            print("SOURCE field.sv",sha(data),file=log)
            for omitted in (False,True):
                d=work/("omit" if omitted else "default")
                d.mkdir()
                (d/"field.sv").write_bytes(data)
                if linux:
                    cmd=["verilator","--lint-only","--timing","-Wno-fatal","-DUVM_NO_DPI","--top-module","gap","-I../lib/src"]
                    if omitted:
                        cmd.append("-DOMIT")
                    cmd+=["../lib/src/uvm_pkg.sv","field.sv"]
                else:
                    cmd=["xvlog","-sv","-L","uvm"]+(["-d","OMIT"] if omitted else [])+["field.sv"]
                status,text=invoke(d,env,log,cmd)
                if not linux and omitted:
                    check(status==1 and "[VRFC 10-8522]" in text and "macro 'uvm_field_int' [field.sv:9]" in text,"Expected argument-count diagnostic")
                else:
                    check(status==0 and not re.search(r"(?m)^(?:ERROR|%Error)",text),"Unexpected compile failure")
                print(name,"omitted" if omitted else "explicit",status,flush=True)
    if not linux:
        subprocess.run(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s","check.py"],cwd=BASE,check=True)
        print("PASS omitted flag compile controls (no simulation)")


if __name__=="__main__":
    main()
