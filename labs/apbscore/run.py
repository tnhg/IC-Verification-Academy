"""Run the unchanged APB4 regression and an independent pin-level oracle."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT,META,VERSIONS,GROUPS,PROBE,BUILD,SWEEP,TRACE,SUMMARY,DETECTED,
                    check,sources,mutate,configs,regress,report_body,matrix,timeline,sweep,vectors)
from runtime import stage


def run(work, outdir, log, fault):
    original = dict(sources())
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    env = stage(work, log)
    files = {}

    def command(line, expected=0, cwd=work, replay=False):
        if not replay:
            print("\n$ " + line, file=log, flush=True)
        proc = subprocess.Popen(line.split(), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=270)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        if not replay or proc.returncode:
            log.write(out)
            print(f"EXIT {proc.returncode}", file=log, flush=True)
        check(proc.returncode == expected, f"Unexpected exit {proc.returncode}: {line}")
        return out

    for tool, version in VERSIONS.items():
        check(command(tool+" --version").splitlines()[0] == version, "Wrong "+tool)
    rtl = original["rtl/apb_regbank.sv"]
    if fault:
        rtl, message = mutate(rtl)
        print(message, file=log)
    else:
        sim = work / "original/sim"
        for name, data in original.items():
            dest = work / "original" / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(data)
        (sim / "regress.sh").chmod(0o755)
        for mode in GROUPS:
            print("Original regression:", mode, flush=True)
            command(BUILD+("" if mode=="normal" else " BUG="+mode), cwd=sim)
            command(regress(mode), int(mode!="normal"), cwd=sim)
            for _, _, name in configs(mode):
                files[name] = (sim/"logs"/Path(name).name).read_bytes()
        files["coverage.csv"] = matrix(files)
        # Original make run pipes through tee. Independently check binary exit status.
        print("Checking 50 direct simulator exits and comparing reports", flush=True)
        for test, seed, name in configs("normal"):
            line = f"./build/Vtb_top +TEST={test} +verilator+seed+{seed} +verilator+error+limit+1000"
            body = report_body(command(line, cwd=sim, replay=True))
            check(body == report_body(files[name].decode("ascii")), "Replay mismatch: "+name)
            print("REPLAY", test, seed, "EXIT 0 MATCH", file=log)
    (work / "apb_regbank.sv").write_bytes(rtl)
    (work / "apb_protocol_checker.sv").write_bytes(original["tb/apb_protocol_checker.sv"])
    shutil.copyfile(ROOT / "probe.sv", work / "probe.sv")
    command(PROBE)
    for line, plan in ([(TRACE,timeline())] if fault else [(SWEEP,sweep()),(TRACE,timeline())]):
        data, message = vectors(plan)
        (work / "vectors.txt").write_bytes(data)
        print(message, file=log)
        command(line, int(fault))
    log.flush()
    from checks import validate
    verdict = DETECTED if fault else SUMMARY
    validate((outdir/"result.log").read_text("utf-8")+verdict+"\n",fault,files)
    return verdict,files


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["apbscore"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dst = runs / ("apbscore.fault.log" if args.fault else "apbscore.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as d:
        outdir = Path(d)
        temp = outdir / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="apbscore-", dir="/tmp") as work:
                    verdict, files = run(Path(work), outdir, log, args.fault)
                for name, data in files.items():
                    (outdir/name).parent.mkdir(exist_ok=True, parents=True)
                    (outdir/name).write_bytes(data)
                    (runs/name).parent.mkdir(exist_ok=True, parents=True)
                    (outdir/name).replace(runs/name)
            except Exception as exc:
                verdict = "FAIL apbscore | " + repr(exc)
            print(verdict, file=log)
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1400:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
