"""Run the pinned AXI4-Stream regression and byte-queue probes in a fresh directory."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from shlex import quote
import signal
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
LABS = next(base / "labs" for base in ROOT.parents if (base / "labs/rtl").is_dir())
IV = LABS / "newrtl/.runtime/icarus"
PY = LABS / "newrtl/.runtime/python/bin/python3"
META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
RTL = "rtl/axis_width_converter.v"
WHEEL = "10b031668dd82c879c1bed9848d8e46ef836b7410a091faec0692edb7461d693"
RECEIPTS = "7a102dad39984b7d4ff0d6bc9489f7b4fc2d59bbca9ffa8b9112dfd86c54293c"
BLOCKS = {"axis_register": (120, 111887, 36213), "axis_fifo": (174, 521765, 129782),
          "axis_width_converter": (350, 144570, 40430), "axis_mux": (63, 95278, 29905),
          "axis_demux": (63, 59743, 17642), "axis_arbiter": (77, 90188, 31310),
          "axis_async_fifo": (240, 0, 720000), "ram_sdp": (84, 1680000, 1680000),
          "ram_tdp": (84, 1680000, 1680000)}
SUMMARY = "PASS axiswide | 1259 tests | 0 failed | 0 skipped"
FAULT = "KEEP_MISMATCH tick=7 packet=1 expected_keep=011 got_keep=111 data=a15544"
DETECTED = "DETECTED axiswide | " + FAULT
PACKETS = "PACKETS PASS bytes=8 packets=2 transfers=3 stalled_cycles=4"
RESET = "RESET PASS discarded=6 stale_transfers=0 restart_bytes=52fa"
SWEEPS = {
    (4, 3): "SWEEP PASS input_bytes=4 output_bytes=3 packets=63 bytes=2016 in=819 out=693 source_waits=525 sink_waits=596",
    (3, 5): "SWEEP PASS input_bytes=3 output_bytes=5 packets=63 bytes=2016 in=1023 out=429 source_waits=97 sink_waits=417",
}


def require(valid, message):
    if not valid:
        raise ValueError(message)


def sources():
    for rel, digest in META["files"].items():
        require(not Path(rel).is_absolute() and ".." not in Path(rel).parts, "Bad path")
        data = (ROOT / "vendor/axiswide" / rel).read_bytes()
        require(sha256(data).hexdigest() == digest, "Source changed: " + rel)
        yield rel, data


def prepare(work, fault, full, log):
    for rel, data in sources():
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (work / "probes.sv").write_bytes((ROOT / "probes.sv").read_bytes())
    if fault:
        path = work / RTL
        original = path.read_text()
        before = "m_keep_r <= pop_keep;"
        after = "m_keep_r <= {M_BYTES{1'b1}};"
        require(original.count(before) == 1, "Mutation target has changed")
        path.write_text(original.replace(before, after))
        print(f"Scratch only: {RTL} {before} => {after}", file=log)

    require((IV / "bin/iverilog").is_file() and (IV / "bin/vvp").is_file(),
            "Missing shared Icarus 12. See README.md")
    tools = work / "bin"
    tools.mkdir()
    (work / "receipts").mkdir()
    env = dict(HOME=str(work), TMPDIR=str(work), LANG="C.UTF-8", PATH=f"{tools}:/usr/bin:/bin",
               LD_LIBRARY_PATH=str(IV / "lib"), PYTHONDONTWRITEBYTECODE="1",
               PYTHONNOUSERSITE="1", PYTHONHASHSEED="0")

    def wrapper(name, code):
        launcher = tools / name
        launcher.write_text("#!/bin/sh\n" + code + "\n")
        launcher.chmod(0o755)

    # Keep the original code and cases. Limit the upstream worker pool and
    # retain the real exit status and both simulator lines for every job.
    wrapper("python3", 'if [ "$1" = scripts/run_tests.py ]; then set -- "$@" -j 5; fi\n'
            + 'exec ' + quote(str(PY)) + ' "$@"')
    wrapper("iverilog", 'exec ' + quote(str(IV / "bin/iverilog")) +
            ' -B ' + quote(str(IV / "lib/ivl")) + ' "$@"')
    wrapper("vvp", 'msg=$(' + quote(str(IV / "bin/vvp")) + ' -M ' +
            quote(str(IV / "lib/ivl")) + ' "$@" 2>&1)\n' + r'''rc=$?
printf '%s\n' "$msg"
if [ "$1" = "-n" ]; then
  tb=$(basename "$2")
  shift 2
  printf '%s %s | %s | %s\n' "$tb" "$*" "$rc" "$msg" >"receipts/$$.txt" || exit 70
fi
exit "$rc"''')
    if full:
        wheel = LABS / "axigpio/.runs/packages/verilator.whl"
        require(wheel.is_file() and sha256(wheel.read_bytes()).hexdigest() == WHEEL,
                "Run python labs/axigpio/extras.py to prepare the optional lint tool")
        with ZipFile(wheel) as archive:
            for item in ("verilated_std.sv", "verilated_std_waiver.vlt"):
                archive.extract("verilator/include/" + item, work)
            exe = tools / "verilator"
            exe.write_bytes(archive.read("verilator/bin/verilator_bin"))
            exe.chmod(0o755)
        env["VERILATOR_ROOT"] = str(work / "verilator")
        print("Verilator wheel SHA256 " + WHEEL, file=log)
    return env


def check_suite(out):
    table = re.findall(r"(?m)^([a-z_]+) +(\d+) +(\d+) +(\d+) +(\d+)$", out)
    require(len(table) == len(BLOCKS), "Missing block results")
    for (name, count, passed, clocks, items), (key, expected) in zip(table, BLOCKS.items()):
        require(name == key and count == passed and tuple(map(int, (count, clocks, items))) == expected,
                "Unexpected counters for " + key)
    require(len(re.findall(r"(?m)^1255/1255 tests passed, 204 testbench builds, "
                           r"4383431 clocks, 4365282 items checked, \d+ s$", out)) == 1,
            "Unexpected upstream total")


def check_receipts(data):
    require(sha256(data).hexdigest() == RECEIPTS, "Simulator results differ from pinned baseline")
    lines = data.decode("ascii").splitlines()
    require(len(lines) == len(set(lines)) == 1255, "Duplicate or missing simulation")
    require(len({line.split()[0] for line in lines}) == 204, "Missing build")
    counts = Counter()
    for line in lines:
        test, rc, result = line.split(" | ")
        name, = [key for key in BLOCKS if test.startswith("tb_" + key + "_")]
        counts[name] += 1
        require(rc == "0" and re.fullmatch(r"PASS (?:clocks=\d+ )?in=[1-9]\d* out=[1-9]\d*"
                                          r"(?: full=\d+ empty=\d+| collisions=\d+)?", result),
                "Invalid simulator outcome")
    require(counts == Counter({k: v[0] for k, v in BLOCKS.items()}), "Missing simulator results")


def collect(work, log):
    paths = list((work / "receipts").glob("*.txt"))
    rows = []
    for path in paths:
        row, finish = path.read_text().splitlines()
        require(re.fullmatch(r"tb/(?:replay\.vh|tb_axis_async_fifo\.v|tb_ram_[st]dp\.v):\d+: "
                             r"\$finish called at [1-9]\d* \(1ps\)", finish),
                "Incomplete simulator output in " + row)
        rows.append(row)
    data = ("\n".join(sorted(rows)) + "\n").encode("ascii")
    check_receipts(data)
    report = work / "results.log"
    report.write_bytes(data)
    publish(report, ROOT / ".runs/axiswide.receipts.log")
    print("VVP verified=1255 unique_builds=204 exit_nonzero=0 sha256=" + RECEIPTS, file=log)


def check_trace(out, fault):
    trace = [line for line in out.splitlines() if line.startswith("TRACE ")]
    require(len(trace) == (8 if fault else 10), "Missing or duplicate trace")
    for tick, row in enumerate(trace):
        source = [("44332211", "1111", 0), ("deadbe55", "0001", 1),
                  ("00a3a2a1", "0111", 1)]
        sd, sk, sl = source[tick] if tick < 3 else ("00000000", "0000", 0)
        md, mk, ml = "000000", "000", 0
        if 2 <= tick <= 4:
            md, mk = "332211", "111"
        elif 5 <= tick <= 7:
            md, mk, ml = "a15544", "111" if fault else "011", 1
        elif tick == 8:
            md, mk, ml = "a3a2a1", "111", 1
        ready = int(tick not in (2, 3, 5, 6))
        expected = (f"TRACE tick={tick} sv={int(tick<3)} sr=1 sd={sd} sk={sk} sl={sl} "
                    f"mv={int(2<=tick<=8)} mr={ready} md={md} mk={mk} ml={ml}")
        require(row == expected, f"Unexpected trace tick={tick}")
    if fault:
        require(out.count("FATAL:") == 1 and "PASS" not in out and
                re.search(r"FATAL: probes\.sv:\d+: " + re.escape(FAULT) + r"\n", out)
                and "Time: 115000  Scope: probes.check_transfer" in out,
                "Did not detect the intended invalid transfer")
    else:
        require(out.count(PACKETS) == 1 and "FATAL:" not in out, "Bad packet result")


def clean(out):
    require(not re.search(r"(?i)\b(?:fail|failed|error|warning|critical|traceback|sorry|unable|timeout|"
                          r"skipped|mismatch)\b|%Error", out), "Unexpected diagnostic")


def run(work, log, fault, full):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    env = prepare(work, fault, full, log)

    def command(args, code=0, limit=60):
        print("\n$ " + " ".join(args), file=log, flush=True)
        proc = subprocess.Popen(args, cwd=work, env=env, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out = proc.communicate(timeout=limit)[0]
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            log.write(proc.communicate()[0])
            raise
        log.write(out)
        print("EXIT", proc.returncode, file=log, flush=True)
        require(proc.returncode == code, f"Unexpected {args[0]} exit {proc.returncode}")
        clean(out)
        if code == 0:
            require("FATAL:" not in out, "Unexpected fatal diagnostic")
        return out

    for name in ("iverilog", "vvp"):
        version = subprocess.check_output([name, "-V"], env=env, cwd=work, text=True,
                                          stderr=subprocess.STDOUT, timeout=20)
        require("version 12.0 (stable)" in version and "Unable" not in version, "Wrong simulator")
        print(version.splitlines()[0], file=log)
    if not fault:
        require("Python 3.11.13" in command(["python3", "-V"]), "Wrong Python")
        if full:
            require("Verilator 5.054" in command(["verilator", "--version"]), "Wrong lint tool")
        print("Upstream full simulation, 5 workers. Please allow a few minutes.", flush=True)
        result = command(["make", "all" if full else "test"], limit=480)
        check_suite(result)
        if full:
            require(result.count("lint: 68/68 parameter sets clean (14 modules)") == 1, "Incomplete lint")
        collect(work, log)
        print(result.strip(), flush=True)
        command(["python3", "scripts/ppa_report.py", "--check"])
    for n, m in ([(4, 3)] if fault else SWEEPS):
        exe = f"probe_{n}_{m}.vvp"
        command(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-s", "probes",
                 f"-Pprobes.I={n}", f"-Pprobes.O={m}", "-o", exe, RTL, "probes.sv"])
        if n == 4:
            trace = command(["vvp", "-N", exe, "+packets"], 1 if fault else 0)
            check_trace(trace, fault)
            if fault:
                return DETECTED
            print(PACKETS)
            require(command(["vvp", "-N", exe, "+reset"]).count(RESET) == 1, "Incomplete reset")
            print(RESET)
        marker = SWEEPS[n, m]
        require(command(["vvp", "-N", exe, "+sweep"]).count(marker) == 1, "Incomplete sweep")
        print(marker)
    return SUMMARY


def publish(source, dest):
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix="export-") as temp:
        stage = Path(temp) / dest.name
        stage.write_bytes(source.read_bytes())
        stage.replace(dest)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", choices=["axiswide"])
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--fault", action="store_true")
    group.add_argument("--all", action="store_true", help="also run upstream lint with Verilator 5.054")
    args = cli.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    suffix = ".fault" if args.fault else ".all" if args.all else ""
    path = runs / f"axiswide{suffix}.log"
    with tempfile.TemporaryDirectory(dir=runs, prefix="stream-") as name:
        temp = Path(name) / "run.log"
        with temp.open("w", encoding="utf-8") as log:
            try:
                # Keep every Make input and build timestamp on one Linux filesystem.
                # Only stage the final records on the Windows mount for atomic replacement.
                with tempfile.TemporaryDirectory(prefix="axiswide-", dir="/tmp") as build:
                    status = run(Path(build), log, args.fault, args.all)
            except Exception as exc:
                status = "FAIL axiswide | " + str(exc)
            print(status, file=log)
        temp.replace(path)
    if status.startswith("FAIL"):
        print(path.read_text(encoding="utf-8")[-1800:], file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
