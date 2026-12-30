"""Verify a fixed vending-machine project with the original Makefile and pin-level probes."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT,META,IV,VVP,SUMMARY,DETECTED,HASHES,PROBES,check,sources,mutate,
                    compile_probe,verify_make,verify_wave,expected,validation_row,validate)

IV_ROOT=ROOT.parent/"newrtl/.runtime/icarus"


def prepare(work,log):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}",file=log)
    tools=work/"bin"
    tools.mkdir()
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",LANG="C.UTF-8",
             IV_HOME=str(IV_ROOT),PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1",PYTHONUNBUFFERED="1")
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
    original=dict(sources())
    env=prepare(work,log)
    files={}

    def stage(dst):
        for rel,raw in original.items():
            dest=dst/rel
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes(raw)

    def command(line, expected=0, cwd=work):
        print("\n$ " + line, file=log, flush=True)
        proc = subprocess.Popen(line.split(), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=120)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        log.write(out)
        print(f"EXIT {proc.returncode}", file=log, flush=True)
        check(proc.returncode == expected, f"Unexpected exit {proc.returncode}: {line}")
        return out

    stage(work)
    if fault:
        data,message=mutate(original["src/main_controller.v"])
        (work/"src/main_controller.v").write_bytes(data)
        print(message,file=log)
    else:
        wave=work/"sim/tb_vending_machine.vcd"
        exe=work/"sim/tb.out"
        for target in HASHES:
            verify_make(target,command("make "+target))
            if target=="sim":
                files["upstream.vcd.txt"]=wave.read_bytes()
                print(verify_wave(files["upstream.vcd.txt"]),file=log)
            if target=="clean":
                check(not wave.exists() and not exe.exists(),"Incomplete clean")
        print("Original simulation, lint and VCD passed",flush=True)
    for name,width in (PROBES[-1:] if fault else PROBES):
        shutil.copyfile(ROOT/(name+".sv"),work/(name+".sv"))
        check(not command(compile_probe(name,width)),"Compiler diagnostic")
        check(command("vvp -N test.vvp",int(fault))==expected(name,width,fault),"Unexpected output from "+name)
        if name=="sales":
            files["sales.txt"]=(work/"sales.txt").read_bytes()
            print(validation_row(files["sales.txt"]),file=log)
    for name,data in files.items():
        (outdir/name).write_bytes(data)
    log.flush()
    verdict=DETECTED if fault else SUMMARY
    validate((outdir/"result.log").read_text("utf-8")+verdict+"\n",fault,files)
    return verdict


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["vending"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dst = runs / ("vending.fault.log" if args.fault else "vending.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as d:
        outdir = Path(d)
        temp = outdir / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="vending-", dir="/tmp") as work:
                    verdict = run(Path(work), outdir, log, args.fault)
            except Exception as exc:
                verdict = "FAIL vending | " + repr(exc)
            print(verdict, file=log)
        if verdict == SUMMARY:
            for name in ("upstream.vcd.txt","sales.txt"):
                (outdir/name).replace(runs/name)
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1500:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
