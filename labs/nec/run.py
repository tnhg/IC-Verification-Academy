"""NEC RTL regression. --all also runs both documented waveform exports."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from checks import (ROOT,META,IV,VVP,PY,RTL,BUILD,COMMANDS,sources,mutation,
                    validate,xml_check)
from model import check,memory,sha
from setup import wheels,CACHE

RUNS=ROOT/".runs"
PY311="511ceceeff184ad742a35583755f5070c0274cc0f0bb5c9218abd939240a2146"


def capture(work,log,kind):
    def say(s):
        print(s,file=log,flush=True)

    say(META["repo"]+" @ "+META["commit"])
    say(datetime.now(timezone.utc).isoformat())
    tools=next(p/"labs/newrtl" for p in ROOT.parents if (p/"labs/newrtl/setup.sh").is_file())
    iv=tools/".runtime/icarus"
    py=work/"python"
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{work}/bin:{py}/bin:/usr/bin:/bin",
             LANG="C.UTF-8",IV=str(iv),PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1",
             COCOTB_RANDOM_SEED="26",PIP_NO_CACHE_DIR="1",PIP_CONFIG_FILE="/dev/null",
             PIP_DISABLE_PIP_VERSION_CHECK="1",LIBPYTHON_LOC=str(py/"lib/libpython3.11.so.1.0"))

    def execute(cmd,wd=work,code=0,show=True):
        if show:
            say("$ "+" ".join(map(str,cmd)))
        child=subprocess.Popen(cmd,cwd=wd,env=dict(env,PWD=str(wd)),stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,start_new_session=True)
        try:
            output=child.communicate(timeout=180)[0]
        except subprocess.TimeoutExpired:
            os.killpg(child.pid,signal.SIGKILL)
            log.write(child.communicate()[0].decode("utf8","replace"))
            raise
        out=output.decode("utf8")
        if show or child.returncode!=code:
            log.write(out)
            say("EXIT "+str(child.returncode))
        check(child.returncode==code,"Unexpected exit for "+str(cmd))
        return out

    (work/"bin").mkdir()
    for tool,opt,version in (("iverilog","-B",IV),("vvp","-M",VVP)):
        check((iv/"bin"/tool).is_file(),"First run bash labs/newrtl/setup.sh")
        exe=work/"bin"/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV/lib"\nexec "$IV/bin/{tool}" {opt} "$IV/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        out=execute([tool,"-V"],show=False)
        check(out.splitlines()[0]==version and "Unable to" not in out,"Unexpected "+tool)
        say(version)
    files=sources()
    if kind=="nec.fault":
        files[RTL],note=mutation(files[RTL])
        say(note)
    else:
        archive=tools/".cache/py311.tar.gz"
        check(archive.is_file() and sha(archive.read_bytes())==PY311,"Prepare labs/newrtl/.cache/py311.tar.gz with setup.sh")
        names=wheels()
        (work/"wheels").mkdir()
        for name in names:
            shutil.copyfile(CACHE/name,work/"wheels"/name)
        execute(["tar","--no-same-owner","-xzf",archive],show=False)
        execute(["python","-B","-m","pip","install","--no-index","--no-compile","--require-hashes",
                 "--find-links",work/"wheels","-r",ROOT/"requirements.txt"],show=False)
        out=execute(["python","-B","-c","import sys,cocotb,pytest; print('Python',sys.version.split()[0],"
                     "'pytest',pytest.__version__,'cocotb',cocotb.__version__)"],show=False)
        check(out.strip()==PY,"Wrong Python environment")
        say(PY)
    for rel,data in files.items():
        dest=work/rel
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(data)

    def original(label):
        wd=work/"test"
        if label=="vcd":
            tb=wd/"tb.v"
            check(tb.read_bytes().count(b"tb.fst")==1,"Waveform export point")
            say("README copy: only tb.fst -> tb.vcd in test/tb.v")
            tb.write_bytes(tb.read_bytes().replace(b"tb.fst",b"tb.vcd"))
        say("RTL "+label+" BEGIN")
        if label=="ci":
            execute(["make","clean"],wd)
        execute(COMMANDS[label].split(),wd)
        execute(["python","-m","cocotb_tools.check_results","results.xml"],wd)
        name="tb.vcd" if label=="vcd" else "tb.fst"
        data=(wd/name).read_bytes()
        check(data.startswith(b"$date" if label=="vcd" else b"\0\0\0\0"),"Invalid "+name)
        say(f"WAVE {name} bytes={len(data)} sha256={sha(data)}")
        if name=="tb.fst":
            (RUNS/(label+".fst")).write_bytes(data)
        # Only the local host identifier is redacted. Preserve original cases and timings.
        raw=(wd/"results.xml").read_bytes()
        xml_check(raw)
        raw,n=re.subn(rb'hostname="[^"]+"',b'hostname="local"',raw)
        check(n==1,"Missing host field")
        (RUNS/(label+".xml")).write_bytes(raw)
        say(f"XML {label}.xml sha256={sha(raw)}")
        say("RTL "+label+" END")

    if kind=="formats":
        original("force")
        original("vcd")
        return
    if kind=="nec":
        original("ci")
    ref=memory()
    (work/"expected.mem").write_bytes(ref)
    (work/"timeline.sv").write_bytes((ROOT/"timeline.sv").read_bytes())
    say("MODEL expected.mem sha256="+sha(ref))
    execute(BUILD.split())
    execute(["vvp","-N","timeline.vvp"],code=1 if kind=="nec.fault" else 0)


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("project",choices=["nec"])
    group=args.add_mutually_exclusive_group()
    group.add_argument("--fault",action="store_true")
    group.add_argument("--all",action="store_true")
    parsed=args.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    RUNS.mkdir(exist_ok=True)
    for kind in (["nec.fault"] if parsed.fault else ["nec","formats"] if parsed.all else ["nec"]):
        path=RUNS/(kind+".log")
        try:
            with tempfile.TemporaryDirectory(prefix="v26-nec-",dir="/tmp") as temp:
                with path.open("w",encoding="utf8") as log:
                    capture(Path(temp),log,kind)
            verdict=validate(RUNS,path.read_text("utf8"),kind)
            with path.open("a",encoding="utf8") as log:
                print(verdict,file=log)
            print(verdict,flush=True)
        except Exception as exc:
            print("FAIL",kind,exc,path,file=sys.stderr)
            return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
