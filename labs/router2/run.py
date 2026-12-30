"""Run the original 2x2 router regression and independent probes, or the isolated negative case."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from checks import (ROOT, META, SEEDS, CASES, VERSION, DETECTED, SUMMARY, PLAY, BUILD,
                    check_upstream, check_vectors, check_trace, clean, require, sources, upstream)
import vectors

sys.path.insert(0, str(ROOT.parent / "nmea"))
from runtime import unpack

OLD = b"(~out_valid) | out_ready;"
NEW = b"(~out_valid) | {2{|out_ready}};"


def run(work, log, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    for rel, data in sources():
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
    env = unpack(work, log)

    def command(line, expected=0):
        print("\n$ " + line, file=log, flush=True)
        proc = subprocess.Popen(line.split(), cwd=work, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=180)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        log.write(out)
        print(f"EXIT {proc.returncode}", file=log, flush=True)
        require(proc.returncode == expected, f"Unexpected status {proc.returncode}: {line}")
        if expected == 0:
            clean(out)
        return out

    require(command("verilator --version").strip() == VERSION, "Wrong Verilator")
    require(command("g++ -dumpfullversion").strip() == "10.5.0", "Wrong compiler")
    if not fault:
        # Respect the Makefile's own C++17 flags. Only the later SV timing
        # probes need the helper's C++20 coroutine environment.
        probe_env = env.copy()
        env.pop("CXXFLAGS")
        env.pop("LDFLAGS")
        for case in SEEDS:
            if case[0] != 1:
                env["SIM_SEED"] = str(case[0])
            print("ENV SIM_SEED=" + env.get("SIM_SEED", "default"), file=log)
            check_upstream(command("make -C sim run"), case)
            print(upstream(*case), flush=True)
        env = probe_env

    # The original sim/ subtree is never changed. A separate copy drives added probes.
    rtl = (work / "sim/packet_router.sv").read_bytes()
    if fault:
        require(rtl.count(OLD) == 1, "Mutation point not unique")
        rtl = rtl.replace(OLD, NEW)
        print("Scratch only: free_out = " + NEW.decode(), file=log)
    (work / "packet_router.sv").write_bytes(rtl)
    if not fault:
        shutil.copyfile(ROOT / "replay.sv", work / "replay.sv")
        command(BUILD.format("replay"))
        for case in CASES:
            driver = getattr(vectors, case)()
            check_vectors(case, driver)
            print(driver.receipt(case), file=log)
            (work / (case + ".vec")).write_bytes(driver.finish())
            report = command(f"./obj_dir/Vreplay +CASE={case} +STEPS={len(driver.rows)}")
            require(report == driver.verdict() + "\n- replay.sv:53: Verilog $finish\n", case)
            print(case, driver.verdict(), flush=True)
    shutil.copyfile(ROOT / "timeline.sv", work / "timeline.sv")
    command(BUILD.format("timeline"))
    check_trace(command(PLAY, -6 if fault else 0), fault)
    return DETECTED if fault else SUMMARY


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["router2"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    dst = runs / ("router2.fault.log" if args.fault else "router2.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as folder:
        temp = Path(folder) / "result.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                with tempfile.TemporaryDirectory(prefix="router2-", dir="/tmp") as work:
                    verdict = run(Path(work), log, args.fault)
            except Exception as exc:
                verdict = "FAIL router2 | " + repr(exc)
            print(verdict, file=log)
        temp.replace(dst)
    if verdict.startswith("FAIL"):
        print(dst.read_text("utf-8")[-1500:], file=sys.stderr)
        return 1
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
