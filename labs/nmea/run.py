"""Reproduce NMEA upstream CI + coverage checks or demonstrate a stalled-read bug."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

from checks import check_probe, check_suite, clean, require
from runtime import ROOT, unpack

META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
RTL = "rtl/nmea_fifo.sv"
BEFORE = b"if (rd_valid && rd_ready)"
AFTER = b"if (rd_valid || rd_ready)"
SUMMARY = "PASS nmea | upstream CI + wave | 8 supplemental seed histograms | FIFO 26 ticks"
DETECTED = "DETECTED nmea | a_hold_byte tick=5 | ready=0 valid=1 expected=a1 got=b2"
COMMANDS = ["make -C sim lint", "make -C sim test N=2000", "make -C sim test_ovf",
            "make -C sim regress", "make -C sim wave"]
SUPPLEMENT = ["./sim/obj_main/Vtb_nmea_core +SEED=%d +N=1000 +ERR=30 +verilator+seed+%d" % (i, i)
              for i in range(1, 9)]
PROBE = "verilator --binary --timing --assert -sv -j 4 -Wall --top-module probe " + RTL + " probe.sv"
VERSIONS = ["verilator --version", "g++ --version"]


def sources():
    for rel, digest in META["files"].items():
        require(not Path(rel).is_absolute() and ".." not in Path(rel).parts, "Invalid vendor path")
        data = (ROOT / "vendor/nmea" / rel).read_bytes()
        require(sha256(data).hexdigest() == digest, "Source mismatch: " + rel)
        yield rel, data


def build(work, log, fault):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    for rel, data in sources():
        if fault and rel == RTL:
            require(data.count(BEFORE) == 1, "Ambiguous injection point")
            data = data.replace(BEFORE, AFTER)
            print(f"Scratch only: {rel} {BEFORE.decode()} => {AFTER.decode()}", file=log)
        dst = work / rel
        dst.parent.mkdir(exist_ok=True, parents=True)
        dst.write_bytes(data)
    (work / "probe.sv").write_bytes((ROOT / "probe.sv").read_bytes())
    print("Checking and unpacking pinned Verilator / GCC tools", flush=True)
    env = unpack(work, log)

    def execute(command):
        print("$", command, flush=True)
        proc = subprocess.Popen(command.split(), cwd=work, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=600 if command.endswith("regress") else 360)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            out = proc.communicate()[0] + "\nTIMEOUT\n"
        return command, out, proc.returncode

    reports = []

    def verify(result, expected=0):
        command, out, code = result
        print("\n$ " + command + "\n" + out + f"EXIT {code}", file=log, flush=True)
        require(code == expected, f"Unexpected exit {code}: {command}")
        if expected == 0:
            clean(out)
        return out

    require("Verilator 5.020 " in verify(execute(VERSIONS[0])), "Wrong Verilator")
    require("10.5.0" in verify(execute(VERSIONS[1])), "Wrong compiler")
    if not fault:
        for command in COMMANDS:
            out = verify(execute(command))
            reports.append(out)
            if command.endswith("regress"):
                require(re.findall(r"^seed (\d+) PASS$", out, re.M) == list("12345678"), "Missing seed")
                for i in range(1, 9):
                    part = (work / f"sim/seed_{i}.log").read_text()
                    print(f"FILE sim/seed_{i}.log\n" + part, file=log, flush=True)
                    clean(part)
                    reports.append(part)
        wave = (work / "sim/tb.vcd").read_bytes()
        require(len(wave) > 100000 and b"$enddefinitions" in wave and b"tb_nmea_core" in wave, "Bad VCD")
        print(f"VCD bytes={len(wave)} sha256={sha256(wave).hexdigest()}", file=log)
        with ThreadPoolExecutor(4) as pool:
            for result in pool.map(execute, SUPPLEMENT):
                reports.append(verify(result))
        coverage = check_suite("\n".join(reports))
        print(coverage, file=log, flush=True)
        print(coverage, flush=True)
    verify(execute(PROBE))
    trace = verify(execute("./obj_dir/Vprobe"), -signal.SIGABRT if fault else 0)
    check_probe(trace, fault)
    return DETECTED if fault else SUMMARY


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["nmea"])
    cli.add_argument("--fault", action="store_true")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    path = runs / ("nmea.fault.log" if args.fault else "nmea.log")
    with tempfile.TemporaryDirectory(dir=runs, prefix="report-") as folder:
        temp = Path(folder) / "result.log"
        with temp.open("w", encoding="utf-8", buffering=1) as log:
            try:
                with tempfile.TemporaryDirectory(prefix="nmea-") as work:
                    verdict = build(Path(work), log, args.fault)
            except Exception as exc:
                verdict = "FAIL nmea | " + repr(exc)
            print(verdict, file=log)
        temp.replace(path)
    if verdict.startswith("FAIL"):
        print(path.read_text("utf-8")[-1600:], file=sys.stderr)
        return 1
    print(verdict, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
