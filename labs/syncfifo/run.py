"""Run the complete upstream FIFO CI and independent queue tests, or a targeted BUG_4 trace."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT, META, IV, VVP, VERILATOR, BUILD, PLAY, COMPILE, TIMED, SUMMARY, DETECTED,
                    MUTATE, require, upstream, sources, check_trace, check_positions, result)
from vectors import PLANS
from witness import capture

IV_ROOT = ROOT.parent/"newrtl/.runtime/icarus"


def prepare(work, log, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}",file=log)
    for name,data in sources():
        path=work/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    for name in ("timeline.sv","replay.sv"):
        shutil.copyfile(ROOT/name,work/name)
    if fault:
        env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{work}/bin:/usr/bin:/bin",LANG="C.UTF-8")
        (work/"bin").mkdir()
    else:
        sys.path.insert(0,str(ROOT.parent/"nmea"))
        from runtime import unpack
        env=unpack(work,log)
    env["IV"]=str(IV_ROOT)
    for tool,opt,version in (("iverilog","-B",IV),("vvp","-M",VVP)):
        require((IV_ROOT/"bin"/tool).is_file(),"Prepare Icarus with labs/newrtl/setup.sh")
        exe=work/"bin"/tool
        exe.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IV/lib"\nexec "$IV/bin/{tool}" {opt} "$IV/lib/ivl" "$@"\n')
        exe.chmod(0o755)
        ver=subprocess.check_output([tool,"-V"],cwd=work,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        require(ver.splitlines()[0]==version and "Unable to" not in ver,"Wrong Icarus")
        print(version,file=log)
    return env


def run(work, outdir, log, fault):
    env = prepare(work, log, fault)

    def command(line, expected=0):
        print("\n$ " + line, file=log, flush=True)
        proc = subprocess.Popen(line.split(), cwd=work, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=120)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        log.write(out)
        print(f"EXIT {proc.returncode}", file=log, flush=True)
        require(proc.returncode == expected, f"Unexpected exit {proc.returncode}: {line}")
        return out

    if not fault:
        require(command("verilator --version")==VERILATOR+"\n", "Wrong Verilator")
        normal=command("make test")
        upstream(normal)
        require((work/"build/run.log").read_text()==normal, "Upstream log mismatch")
        require((work/"build/dump.vcd").stat().st_size>0,"Missing waveform")
        require(command("make mutate")==MUTATE,"Unexpected mutation result")
        for i in range(1,5):
            raw=(work/f"build/mutate_BUG_{i}.log").read_text("utf-8")
            upstream(raw,i)
            print(f"BEGIN BUG_{i}",file=log)
            log.write(raw)
            print(f"END BUG_{i}",file=log)
        # This target can skip if Verilator is missing. Require the tool and its silent success.
        require(command("make lint")=="","Lint skipped or diagnostic")
        print("Upstream 10 groups passed, 4 mutations caught, Verilator lint clean",flush=True)
        (outdir/"witness.log").write_bytes(capture(work,env).encode("utf-8"))
        print("Depth 2: normal and BUG_1, 124 paths each, all 1280 edges matched",flush=True)
        for factory in PLANS:
            plan=factory()
            print(plan.stamp,file=log)
            (work/"stimulus.txt").write_bytes(plan.rows)
            require(command(BUILD.format(plan.depth))=="","Probe compile diagnostic")
            require(command(PLAY.format(plan.cycles))==result(plan),"Wrong replay "+plan.name)
            print(plan.name,plan.result,flush=True)
            if plan.depth==4:
                data=(work/"positions.txt").read_bytes()
                receipt=check_positions(data,plan)
                (outdir/"positions.txt").write_bytes(data)
                print(receipt,file=log)
    require(command(COMPILE.format("-DBUG_4 " if fault else ""))=="","Timeline compile diagnostic")
    check_trace(command(TIMED,1 if fault else 0),fault)
    return DETECTED if fault else SUMMARY


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["syncfifo"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dst = runs / ("syncfifo.fault.log" if args.fault else "syncfifo.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as d:
        outdir = Path(d)
        temp = outdir / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="syncfifo-", dir="/tmp") as work:
                    verdict = run(Path(work), outdir, log, args.fault)
            except Exception as exc:
                verdict = "FAIL syncfifo | " + repr(exc)
            print(verdict, file=log)
        if verdict == SUMMARY:
            (outdir / "witness.log").replace(runs / "witness.log")
            (outdir / "positions.txt").replace(runs / "positions.txt")
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1500:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
