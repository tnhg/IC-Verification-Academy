"""Execute all four original cache simulations, lint and synthesis plus independent bus tests."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT,META,IV,VVP,VLT,YOS,LINT,SYNTH,SYNTH_CMD,CONFIGS,FAULT_WRITES,SUMMARY,DETECTED,
                    check,sources,mutate,upstream,diagnostic,original_output,synth_receipt,compile_probe,trials,
                    probe_cmd,expected,receipt,validate,vectors,writes)

IV_ROOT=ROOT.parent/"newrtl/.runtime/icarus"


def prepare(work,log):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}",file=log)
    for name,data in sources():
        path=work/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    shutil.copyfile(ROOT/"probe.sv",work/"probe.sv")
    tools=work/"bin"
    tools.mkdir()
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",LANG="C.UTF-8",IV_HOME=str(IV_ROOT))
    for tool,opt,version in (("iverilog","-B",IV),("vvp","-M",VVP)):
        check((IV_ROOT/"bin"/tool).is_file(),"Prepare Icarus with labs/newrtl/setup.sh")
        exe=tools/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV_HOME/lib"\nexec "$IV_HOME/bin/{tool}" {opt} "$IV_HOME/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        ver=subprocess.check_output([tool,"-V"],cwd=work,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        check(ver.splitlines()[0]==version and "Unable to" not in ver,"Wrong Icarus")
        print(version,file=log)
    return env


def run(work,outdir,log,fault):
    env=prepare(work,log)
    files={}

    def command(line,rc=0):
        print("\n$ "+line,file=log,flush=True)
        args=["yosys","-p",SYNTH] if line==SYNTH_CMD else line.split()
        proc=subprocess.Popen(args,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            raw=proc.communicate(timeout=150)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            log.write(proc.communicate()[0].decode("utf-8","replace"))
            raise
        if line==SYNTH_CMD:
            files["synth.log"]=raw
            (outdir/"synth.log").write_bytes(raw)
            out=synth_receipt(raw)
        else:
            out=raw.decode()
        log.write(out)
        print(f"EXIT {proc.returncode}",file=log,flush=True)
        check(proc.returncode==rc,f"Wrong return code: {line}")
        return out

    if fault:
        path=work/"rtl/cache_controller.v"
        data,message=mutate(path.read_bytes())
        path.write_bytes(data)
        print(message,file=log)
    else:
        for cfg in CONFIGS[:4]:
            ways=cfg[0]
            check(command(upstream(ways))==diagnostic(cfg,True),"Changed compiler diagnostic")
            original_output(ways,command("vvp cache_tb.vvp"))
            print(ways,"way original passed",flush=True)
        sys.path[:0]=[str(ROOT.parent/folder) for folder in ("nmea","apbtimer")]
        from runtime import unpack
        from extras import extract
        aux=work/"packages"
        aux.mkdir()
        other=unpack(aux,log)
        extract(aux,other,log)
        other.update(PATH=f"{work}/bin:{aux}/bin:/usr/bin:/bin",IV_HOME=env["IV_HOME"])
        env=other
        check(command("verilator --version")==VLT+"\n","Wrong Verilator")
        original_output(LINT,command(LINT))
        check(command("yosys -V")==YOS+"\n","Wrong Yosys")
        command(SYNTH_CMD)
        print("Original lint and synthesis checked",flush=True)

    prev=None
    masks=[]
    records=[]
    for cfg,mode,cycles,mask in trials(fault):
        if prev!=cfg:
            check(command(compile_probe(cfg))==diagnostic(cfg),"Unexpected compiler diagnostic")
            prev=cfg
        (work/"vectors.hex").write_bytes(vectors(cycles))
        record=work/"writes.txt"
        if record.exists():
            record.unlink()
        out=command(probe_cmd(mode,cycles),int(fault))
        check(out==expected(mode,cycles,mask,fault),"Unexpected bus response")
        actual=record.read_bytes()
        check(actual==(FAULT_WRITES if fault else writes(cycles)),"Mismatch in memory writes")
        if fault:
            files["fault-writes.txt"]=actual
            print("FAULT WRITE "+actual.decode().strip(),file=log)
        else:
            records.append(actual)
            if mode:
                masks.append(out.split("MASK ",1)[1].splitlines()[0]+"\n")
            print(receipt(cfg,cycles),file=log)
    if not fault:
        files.update({"masks.txt":"".join(masks).encode(),"writes.txt":b"".join(records)})
    log.flush()
    verdict=DETECTED if fault else SUMMARY
    validate((outdir/"result.log").read_text("utf-8")+verdict+"\n",fault,files)
    for name,data in files.items():
        (outdir/name).write_bytes(data)
    return verdict


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project",choices=["cachewb"])
    cli.add_argument("--fault",action="store_true")
    args=cli.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3",
                                "-B","-s","run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    runs=ROOT/".runs"
    runs.mkdir(exist_ok=True)
    dst=runs/("cachewb.fault.log" if args.fault else "cachewb.log")
    with tempfile.TemporaryDirectory(dir=runs,prefix="report-") as d:
        outdir=Path(d)
        temp=outdir/"result.log"
        with temp.open("w",encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="cachewb-",dir="/tmp") as work:
                    verdict=run(Path(work),outdir,log,args.fault)
            except Exception as exc:
                verdict="FAIL cachewb | "+repr(exc)
            print(verdict,file=log)
        if verdict in (SUMMARY,DETECTED):
            for name in (["fault-writes.txt"] if args.fault else ["synth.log","masks.txt","writes.txt"]):
                (outdir/name).replace(runs/name)
        elif (outdir/"synth.log").exists():
            (outdir/"synth.log").replace(runs/"failed-synth.log")
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1000:],file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__=="__main__":
    sys.exit(main())
