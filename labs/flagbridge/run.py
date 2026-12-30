"""Recompile the same three exercise pairs on each selected toolchain. No download or install."""
import argparse
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from inputs import BASE, MODES, ROOT, SCENES, REVISIONS, check, core31, header, sha, sources

FILES = "irq_if.sv irq_pkg.svh explicit_pkg.sv bridge.sv".split()
VARGS = "--timing --vpi --assert -Wno-fatal --top-module fixture -Ilib/src -Ilib/src/macros -I.".split()


def command(args, wd, env, log, expected=0, timeout=480):
    print("$",*args,file=log,flush=True)
    exe = shutil.which(args[0],path=env["PATH"]) if not args[0].startswith("./") else args[0]
    check(exe, "Missing "+args[0])
    proc = subprocess.Popen([exe,*args[1:]],cwd=wd,env=env,stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=os.name!="nt")
    try:
        out,_ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name=="nt":
            proc.kill()
        else:
            os.killpg(proc.pid,signal.SIGKILL)
        proc.wait()
        raise
    text = out.decode("utf8","backslashreplace").replace("\r","")
    for prefix in (str(wd),wd.as_posix()):
        text=text.replace(prefix+"/","").replace(prefix+"\\","")
    text=re.sub(r"(?m)^(UVM_\w+) \S*:.*?[/\\]xlnx_uvm_package\.sv\(",r"\1 <uvm>/xlnx_uvm_package.sv(",text)
    text=re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]xlnx_uvm_package\.sv',"<uvm>/xlnx_uvm_package.sv",text)
    text=re.sub(r"(?m)^Running: .+?[/\\]xelab\.exe ", "Running: xelab ",text)
    text=re.sub(r"(?m)[ \t]+$", "",text)
    print(text.rstrip(),file=log)
    print("EXIT",proc.returncode,file=log,flush=True)
    check(proc.returncode==expected,"Unexpected exit code for "+args[0])
    return text


def tools(wd,mode,log):
    helper=ROOT/"labs/credit/runtime.py"
    check(sha(helper.read_bytes())=="fc9a8fa89798868f38dbdeda085b50a13e8548584aeb13ecb9df03205c7879f1","Toolchain helper")
    spec=importlib.util.spec_from_file_location("credit_tools",helper)
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    env=lib.stage(wd,log)
    env["MAKEFLAGS"]+=" -s"
    if mode=="v32":
        (wd/"uvm").rename(wd/"lib")
    else:
        for name,data in core31():
            path=wd/"lib"/name
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(data)
    env["UVM_HOME"]=str(wd/"lib")
    print("UVM_HOME lib "+REVISIONS[mode.split("-")[0]],file=log)
    for name in ("verilator","g++"):
        command([name,"--version"],wd,env,log)
    return env


def simulate(wd,mode,log,folder):
    log.write(header(mode))
    for name,data in sources().items():
        (wd/name).write_bytes(data)
    if mode=="x12":
        env=os.environ.copy()
        env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
        command(["xvlog","-sv","-L","uvm","-i",".",*FILES],wd,env,log)
        command("xelab -timescale 1ns/1ps -L uvm fixture -s field_bridge -mt 4".split(),wd,env,log)
    else:
        env=tools(wd,mode,log)
        if mode in ("a31","v32"):
            with (folder/(mode+"-lint.log")).open("w",encoding="utf-8",newline="\n") as diagnostic:
                diagnostic.write(header(mode))
                lint=["verilator","--lint-only",*VARGS,"lib/src/uvm_pkg.sv","fixture.sv"]
                text=command(lint,wd,env,diagnostic,expected=1)
                check("Member 'big_endian' not found in class 'uvm_packer'" in text,"Unexpected lint failure")
        defs=[] if mode=="v32" else ["-DUVM_NO_DPI"]
        if mode=="a31-legacy":
            defs.append("-DUVM_LEGACY_FIELD_MACRO_SEMANTICS")
        elif mode=="a31-readme":
            defs.append("-DUVM_LEGACY_FIELD_SEMANTICS")
        dpi=["--exe","lib/src/dpi/uvm_dpi.cc"] if mode=="v32" else []
        cmd=["verilator","--binary","--build-jobs","4",*VARGS,*defs,
             "-CFLAGS","-I../lib/src/dpi","--Mdir","obj","lib/src/uvm_pkg.sv",*FILES,*dpi]
        command(cmd,wd,env,log)
    for key in SCENES:
        for fault in (False,True):
            print("SIM",key,"fault" if fault else "normal",file=log)
            if mode=="x12":
                args="-testplusarg CASE="+key+"\n"+("-testplusarg FAULT\n" if fault else "")
                (wd/"test.args").write_bytes(args.encode())
                log.write("test.args\n"+args)
                cmd="xsim field_bridge -R -f test.args -sv_seed 1".split()
            else:
                cmd=["./obj/Vfixture","+CASE="+key]+(["+FAULT"] if fault else [])
            command(cmd,wd,env,log,timeout=90)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=(*MODES,"all"),nargs="?",default="all")
    args=parser.parse_args()
    folder=BASE/".runs"
    folder.mkdir(exist_ok=True)
    for mode in MODES if args.mode=="all" else (args.mode,):
        if mode!="x12" and os.name=="nt":
            subprocess.run(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s","run.py",mode],
                           cwd=BASE,check=True)
            continue
        if os.name!="nt":
            import resource
            resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        path=folder/(mode+".log")
        print("BUILD",mode,flush=True)
        with tempfile.TemporaryDirectory(prefix="flag-",dir=folder if mode=="x12" else "/tmp") as tmp:
            with path.open("w",encoding="utf-8",newline="\n") as log:
                simulate(Path(tmp),mode,log,folder)
        from audit import verify
        verify(folder,mode)
        print("PASS",mode,"3 baseline and 3 detected. See .runs/"+path.name,flush=True)


if __name__=="__main__":
    main()
