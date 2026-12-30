"""Run the original SPI self-check, lint and independent tests. --wave opens a private Xvfb viewer."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from model import check,memory,sha
from checks import HEADER,IV,VVP,RTL,BUILD,ROOT,sources,mutation,validate

RUNS=ROOT/".runs"
CREDIT="fc9a8fa89798868f38dbdeda085b50a13e8548584aeb13ecb9df03205c7879f1"


def capture(work,log,kind):
    def say(*parts):
        print(*parts,file=log,flush=True)
    say(HEADER)
    say(datetime.now(timezone.utc).isoformat())
    labs=next(p/"labs" for p in ROOT.parents if (p/"labs/newrtl/setup.sh").is_file())
    wd=work/"spi"
    files=sources()
    if kind=="spislave":
        check(sha((labs/"credit/runtime.py").read_bytes())==CREDIT,"Check credit/runtime.py")
        sys.path.insert(0,str(labs/"credit"))
        import runtime
        with (RUNS/"tools.log").open("w") as tools:
            env=runtime.stage(work,tools)
        env.pop("MAKEFLAGS",None)
    else:
        (work/"bin").mkdir()
        env=dict(HOME=str(work),TMPDIR=str(work),LANG="C.UTF-8",PATH=f"{work}/bin:/usr/bin:/bin",
                 PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1")
    iv=labs/"newrtl/.runtime/icarus"
    env.update(PWD=str(wd),IV=str(iv))
    wd.mkdir()

    def execute(cmd,code=0,show=True):
        if show:
            say("$",cmd)
        child=subprocess.Popen(cmd.split(),env=env,cwd=wd,start_new_session=True,stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT)
        try:
            data=child.communicate(timeout=90)[0]
        except subprocess.TimeoutExpired:
            os.killpg(child.pid,signal.SIGKILL)
            log.write(child.communicate()[0].decode("utf8","replace"))
            raise
        result=data.decode("utf8")
        if show or child.returncode!=code:
            log.write(result)
            say("EXIT",child.returncode)
        check(child.returncode==code,"Unexpected exit for "+cmd)
        return result

    for tool,opt,version in (("iverilog","-B",IV),("vvp","-M",VVP)):
        check((iv/"bin"/tool).is_file(),"First run bash labs/newrtl/setup.sh")
        exe=work/"bin"/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV/lib"\nexec "$IV/bin/{tool}" {opt} "$IV/lib/ivl" "$@"\n')
        exe.chmod(0o700)
        out=execute(tool+" -V",show=False)
        check(out.splitlines()[0]==version and "Unable to" not in out,"Unexpected "+tool)
        say(version)
    fault=kind=="spislave.fault"
    if fault:
        files[RTL],note=mutation(files[RTL])
        say(note)
    for rel,data in files.items():
        dest=wd/rel
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(data)
    if kind=="wave":
        from viewer import measure
        measure(work,env,log)
        data=(wd/"build/tb_baby_spi_top.vcd").read_bytes()
        check(data.startswith(b"$date") and b"\n#650220000\n" in data,"Unexpected VCD")
        (RUNS/"tb_baby_spi_top.vcd").write_bytes(data)
        say("VCD",len(data),sha(data))
        return
    if not fault:
        for cmd in ("verilator --version","make sim","make lint","make clean"):
            execute(cmd)
        (wd/"sweep.sv").write_bytes((ROOT/"sweep.sv").read_bytes())
        execute(BUILD.format("sweep"))
        execute("vvp -N sweep.vvp")
    ref=memory()
    (wd/"expected.mem").write_bytes(ref)
    (wd/"timeline.sv").write_bytes((ROOT/"timeline.sv").read_bytes())
    say("MODEL expected.mem sha256="+sha(ref))
    execute(BUILD.format("timeline"))
    execute("vvp -N timeline.vvp",int(fault))


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("project",choices=["spislave"])
    group=args.add_mutually_exclusive_group()
    group.add_argument("--fault",action="store_true")
    group.add_argument("--wave",action="store_true")
    parsed=args.parse_args()
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                "run.py",*sys.argv[1:]],cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    RUNS.mkdir(exist_ok=True)
    kind="spislave.fault" if parsed.fault else "wave" if parsed.wave else "spislave"
    path=RUNS/(kind+".log")
    try:
        with tempfile.TemporaryDirectory(prefix="v27-spi-",dir="/tmp") as temp:
            with path.open("w",encoding="utf8") as log:
                capture(Path(temp),log,kind)
        verdict=validate(path.read_text("utf8"),kind)
        with path.open("a",encoding="utf8") as log:
            print(verdict,file=log)
        print(verdict,flush=True)
    except Exception as exc:
        print("FAIL",kind,exc,path,file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
