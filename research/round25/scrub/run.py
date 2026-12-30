"""Replay four SRAM timelines and a separate address matrix, each in a new isolated directory."""
from datetime import datetime,timezone
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
LABS=next(p/"labs" for p in ROOT.parents if (p/"labs/secded/source.json").is_file())
RTL=LABS/"secded/vendor/secded/rtl/secded_sram.sv"
CASES=("normal","blind","stale","steal")
BUILD="iverilog -g2012 -Wall -s tb -Ptb.BUG={} -o sim.vvp secded_sram.sv controller.sv tb.sv"
MATRIX="iverilog -g2012 -Wall -s matrix -o sim.vvp secded_sram.sv controller.sv matrix.sv"
PLAY="vvp -N sim.vvp"


def run(d,mode,log):
    from model import source
    manifest=source()
    bug=0 if mode=="matrix" else CASES.index(mode)
    print(manifest["repo"],"@",manifest["commit"],file=log)
    print(datetime.now(timezone.utc).isoformat(),file=log)
    print("RTL sha256="+manifest["files"]["rtl/secded_sram.sv"],file=log)
    print("CASE",mode,"BUG="+str(bug),file=log)
    for p in (RTL,ROOT/"controller.sv",ROOT/"tb.sv",ROOT/"matrix.sv"):
        (d/p.name).write_bytes(p.read_bytes())
    iv=LABS/"newrtl/.runtime/icarus"
    env=dict(HOME=str(d),TMPDIR=str(d),PATH=f"{d}:/usr/bin:/bin",LANG="C.UTF-8",IV_HOME=str(iv))
    for tool,opt in (("iverilog","-B"),("vvp","-M")):
        if not (iv/"bin"/tool).is_file():
            raise FileNotFoundError("First prepare Icarus with labs/newrtl/setup.sh")
        exe=d/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV_HOME/lib"\nexec "$IV_HOME/bin/{tool}" {opt} "$IV_HOME/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        out=subprocess.check_output([tool,"-V"],cwd=d,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        if "Unable to" in out:
            raise RuntimeError(out)
        print(out.splitlines()[0],file=log)
    for cmd,expected in [(MATRIX if mode=="matrix" else BUILD.format(bug),0),(PLAY,int(bug!=0))]:
        print("$ "+cmd,file=log,flush=True)
        proc=subprocess.run(cmd.split(),cwd=d,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=150)
        print("EXIT",proc.returncode,file=log,flush=True)
        if proc.returncode!=expected:
            raise RuntimeError("Wrong exit status for "+cmd)


def main():
    if os.name=="nt":
        return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s","run.py"],cwd=ROOT)
    from model import validate
    output=ROOT/".runs"
    output.mkdir(exist_ok=True)
    for mode in (*CASES,"matrix"):
        path=output/(mode+".log")
        with tempfile.TemporaryDirectory(prefix="ic-scrub-",dir="/tmp") as td:
            with path.open("w",encoding="utf8") as log:
                run(Path(td),mode,log)
        verdict=validate(path.read_text("utf8"),mode)
        with path.open("a",encoding="utf8") as log:
            print(verdict,file=log)
        print(verdict)
    return 0


if __name__=="__main__":
    sys.exit(main())
