"""Run the five UART formats, lint, waveform reproduction and four independent probes."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT, META, IV, VVP, VERILATOR, SPECS, LINT, TEST, WAVE, SUMMARY, DETECTED,
                    check, verify_subtest, sources, host_result, trace_result, matrix_result,
                    FORMATS, compile_probe, mutate, simulate_probe, verify_svg, validate)

IV_ROOT = ROOT.parent/"newrtl/.runtime/icarus"


def prepare(work, log, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}",file=log)
    for name,data in sources():
        path=work/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    for name in ("timeline.sv","samples.sv","formats.sv","host.sv"):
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
        check((IV_ROOT/"bin"/tool).is_file(),"Prepare Icarus with labs/newrtl/setup.sh")
        exe=work/"bin"/tool
        launch=f'"$IV/bin/{tool}" {opt} "$IV/lib/ivl" "$@"'
        # Keep make test's own verdict AND capture each inner command and return code.
        observe = ''
        if tool=="vvp":
            observe=('case "$2" in build/tb_*.vvp)\n'
                     f'  {launch} >"$2.log" 2>&1\n'
                     '  rc=$?\n  echo "$rc" >"$2.exit"\n  cat "$2.log"\n  exit "$rc";;\nesac\n')
        exe.write_text('#!/bin/sh\nexport LD_LIBRARY_PATH="$IV/lib"\n'+observe+'exec '+launch+'\n')
        exe.chmod(0o755)
        ver=subprocess.check_output([tool,"-V"],cwd=work,env=env,text=True,stderr=subprocess.STDOUT,timeout=20)
        check(ver.splitlines()[0]==version and "Unable to" not in ver,"Wrong Icarus")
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
        check(proc.returncode == expected, f"Unexpected exit {proc.returncode}: {line}")
        return out

    def probe(name, want, osample=None):
        check(not command(compile_probe(name,osample)),"Probe compiler diagnostic")
        observed=command(simulate_probe(name),int(fault))
        check(observed==want,"Unexpected response from "+name)
    if not fault:
        check(command("verilator --version")==VERILATOR+"\n", "Wrong Verilator")
        check(command("make lint")==LINT,"Unexpected lint output")
        check(command("make test")==TEST,"Incomplete or failed regression")
        for spec in SPECS:
            name=spec[0]
            base=f"build/tb_{name}.vvp"
            raw=(work/(base+".log")).read_text("utf-8")
            rc=int((work/(base+".exit")).read_text().strip())
            print(f"BEGIN {name}\n{raw}END {name} exit={rc}",file=log)
            check(rc==0,"Simulator failed in "+name)
            verify_subtest(raw,spec)
        # Require creation of both files, not just the presence of their archived originals.
        for which in ("frame","errors"):
            (work/f"docs/img/wave_{which}.svg").unlink()
        for line, expected in WAVE:
            check(command(line)==expected,"Waveform reproduction failed")
        for which in ("frame","errors"):
            rel=f"docs/img/wave_{which}.svg"
            print(verify_svg(rel,(work/rel).read_bytes()),file=log)
        print("Upstream 5 configurations, 3 lint passes and 2 waveforms verified",flush=True)
        probe("formats",FORMATS)
        probe("host",host_result())
        matrix=b""
        for osample in (8,16):
            outcome, expected = matrix_result(osample)
            probe("samples",outcome,osample)
            observed=(work/"samples.txt").read_bytes()
            check(observed==expected,"Wrong sample sweep")
            matrix+=observed
        (outdir/"samples.txt").write_bytes(matrix)
    else:
        path=work/"rtl/uart_rx.v"
        modified,receipt=mutate(path.read_bytes())
        path.write_bytes(modified)
        print(receipt,file=log)
    probe("timeline",trace_result(fault))
    verdict=DETECTED if fault else SUMMARY
    log.flush()
    validate((outdir/"result.log").read_text("utf-8")+verdict+"\n",fault,None if fault else matrix)
    return verdict


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["uartvote"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dst = runs / ("uartvote.fault.log" if args.fault else "uartvote.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as d:
        outdir = Path(d)
        temp = outdir / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="uartvote-", dir="/tmp") as work:
                    verdict = run(Path(work), outdir, log, args.fault)
            except Exception as exc:
                verdict = "FAIL uartvote | " + repr(exc)
            print(verdict, file=log)
        if verdict == SUMMARY:
            (outdir / "samples.txt").replace(runs / "samples.txt")
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1500:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
