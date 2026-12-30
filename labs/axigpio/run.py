"""Run the original AXI4-Lite suite and independent tests, or check a W1C mutation."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
LABS = next(base / "labs" for base in ROOT.parents if (base / "labs/rtl").is_dir())
IV = LABS / "newrtl/.runtime/icarus"
META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
RTL = ["rtl/gpio_core.v", "rtl/timer_core.v", "rtl/axi4l_gpio_timer.v"]
OLD = "(int_sts_q & ~w1c_mask) | hw_event;"
NEW = "(int_sts_q | hw_event) & ~w1c_mask;"
FAILURE = "[FAIL] HW OVF wins over same-cycle W1C: got 0, expected 1 (t=5365000)"
FAULT = "W1C_COLLISION tick=3 expected_irq=1 got_irq=0 expected_sts=00000001 got_sts=00000000"
SUMMARY = "PASS axigpio | 12 tests | 0 failed | 0 skipped"
DETECTED = "DETECTED axigpio | " + FAULT
FULL = "PASS axigpio | make all + wave + clean | 3 lint configurations | 0 structural problems"
MARKERS = {
    "lanes": "LANES PASS combinations=48 gpio_width=32",
    "recover": "RECOVER PASS half_resets=2 slverr=4 out=71b2c498",
    "collision": "COLLISION PASS irq_at_event=1 status=00000001 delayed_clear=00000000"
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sources():
    for rel, digest in META["files"].items():
        require(not Path(rel).is_absolute() and ".." not in Path(rel).parts, "Bad path")
        data = (ROOT / "vendor/axigpio" / rel).read_bytes()
        require(sha256(data).hexdigest() == digest, "Source changed: " + rel)
        yield rel, data


def prepare(work, log, fault):
    for name, data in sources():
        dst = work / name
        dst.parent.mkdir(exist_ok=True, parents=True)
        dst.write_bytes(data)
    (work / "probes.sv").write_bytes((ROOT / "probes.sv").read_bytes())
    if fault:
        timer = work / "rtl/timer_core.v"
        data = timer.read_text()
        require(data.count(OLD) == 1, "Expected unique W1C assignment")
        timer.write_text(data.replace(OLD, NEW))
        print(f"Scratch only: rtl/timer_core.v {OLD} => {NEW}", file=log)

    # Local wrappers only locate the shared Icarus libraries. The Makefile
    # and its compiler/simulator arguments are unchanged.
    (work / "bin").mkdir()
    for name, option in (("iverilog", "-B"), ("vvp", "-M")):
        exe = IV / "bin" / name
        require(exe.is_file(), "Missing shared Icarus. See README.md")
        wrapper = work / "bin" / name
        wrapper.write_text("#!/bin/sh\nexec " + shlex.quote(str(exe)) + " " + option
                           + " " + shlex.quote(str(IV / "lib/ivl")) + ' "$@"\n')
        wrapper.chmod(0o755)
    env = dict(PATH=f"{work}/bin:/usr/bin:/bin", HOME=str(work), TMPDIR=str(work),
               LD_LIBRARY_PATH=str(IV / "lib"), LANG="C.UTF-8")
    for name in ("iverilog", "vvp"):
        output = subprocess.check_output([name, "-V"], env=env, cwd=work,
                                         stderr=subprocess.STDOUT, text=True, timeout=20)
        line = output.splitlines()[0]
        require("version 12.0 (stable)" in line and "Unable" not in output, "Wrong tool " + line)
        print(line, file=log)
    return env


def no_diagnostics(out):
    require(not re.search(r"(?i)\b(?:warning|critical|traceback|sorry|unable|timeout|skipped)\b|"
                          r"^%Error|^ERROR:|\[AXI4L-CHK FAIL\]", out, re.M), "Unexpected diagnostic")


def check_upstream(out, fault=False):
    no_diagnostics(out)
    require(re.findall(r"(?m)^\[TEST (\d+)\]", out) == list("123456789"), "Missing upstream tests")
    require("Randomized AXI4-Lite stress test (200 iterations)" in out, "Random test missing")
    for label, value in (("Checks passed", 855 if fault else 856),
                         ("Checks failed", int(fault)), ("AXI4L errors", 0)):
        require(re.findall(rf"(?m)^{label} +: (.+)$", out) == [str(value)], "Bad " + label)
    if fault:
        require(out.count(FAILURE) == 1 and out.count("[FAIL]") == 1 and
                out.index("[TEST 7]") < out.index(FAILURE) < out.index("[TEST 8]") and
                out.count("RESULT: FAILED") == 1 and out.count("FATAL:") == 1 and
                "FATAL: tb/tb_axi4l_gpio_timer.sv:865:" in out and
                "make: *** [Makefile:16: sim] Error 1" in out and "PASSED" not in out,
                "Mutation did not fail exactly the upstream priority check")
    else:
        require(out.count("RESULT: ALL TESTS PASSED") == 1 and
                out.count("$finish called at 23865000 (1ps)") == 1 and
                not re.search(r"FAIL|FATAL|Error \d+", out), "Upstream simulation incomplete")


def check_collision(out, fault):
    no_diagnostics(out)
    rows = re.findall(r"(?m)^TRACE tick=(\d+) aw=([01]) w=([01]) b=([01]) ar=([01]) r=([01]) "
                      r"addr=(\w+) data=(\w+) strb=(\w+) count=(\d+) irq=([01]) rv=([01]) rd=(\w+)$", out)
    n = 5 if fault else 9
    require(len(rows) == out.count("TRACE tick=") == n, "Missing trace")
    for i, row in enumerate(rows):
        irq = int(not fault and 3 <= i <= 5)
        value = int(not fault and 4 <= i <= 6)
        action = ("11000", "00100", "10000", "01000", "00110", "00001", "11000", "00110", "00001")[i]
        addr = "030" if i == 0 else "044" if i in (2, 4, 6, 7) else "000"
        data = "00000029" if i == 0 else "00000001" if i in (3, 6) else "00000000"
        strb = "f" if i == 0 else "1" if i in (3, 6) else "0"
        expected = (str(i), *action, addr, data, strb, str(max(0, 2-i)),
                    str(irq), str(int(i in (4, 7))), f"{value:08x}")
        require(row == expected, f"Unexpected trace at tick {i}")
    if fault:
        require(out.count("FATAL:") == 1 and "PASS" not in out and
                re.search(r"FATAL: probes\.sv:\d+: " + re.escape(FAULT) + r"\n", out),
                "Mutation was not detected by the independent probe")
    else:
        require(out.count(MARKERS["collision"]) == 1 and "FATAL:" not in out,
                "Did not confirm normal priority and delayed clear")


def run(work, log, fault, full):
    print(f"{META['repo']} @ {META['commit']}\n{datetime.now(timezone.utc).isoformat()}", file=log)
    env = prepare(work, log, fault)

    def cmd(args, code=0):
        print("\n$ " + " ".join(args), file=log, flush=True)
        p = subprocess.run(args, env=env, cwd=work, text=True, timeout=60,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(p.stdout, end="", file=log)
        print(f"EXIT {p.returncode}", file=log, flush=True)
        require(p.returncode == code, f"{args[0]} returned {p.returncode}, expected {code}")
        no_diagnostics(p.stdout)
        if not code:
            require(not re.search(r"FAIL|FATAL|Error \d+", p.stdout), "Unexpected failure")
        return p.stdout

    if full:
        from extras import extract
        extract(work, env, log)
        out = cmd(["make", "all"])
        check_upstream(out)
        require(out.count("verilator --lint-only -Wall") == out.count("Verilator 5.054") == 3,
                "Incomplete lint")
        stats = (work / "build/yosys_stat.txt").read_text()
        print("YOSYS REPORT\n" + stats, file=log)
        no_diagnostics(stats)
        require("found and reported 0 problems." in stats and "Yosys 0.9" in stats and
                "check -assert" in stats, "Unexpected structural report")
        check_upstream(cmd(["make", "wave"]))
        vcd = work / "build/tb_axi4l_gpio_timer.vcd"
        trace = vcd.read_text()
        require("$scope module tb_axi4l_gpio_timer $end" in trace and
                re.findall(r"(?m)^#(\d+)$", trace)[-1] == "23865000", "Incomplete VCD")
        print(f"VCD bytes={vcd.stat().st_size} end_ps=23865000", file=log)
        publish(vcd, ROOT / ".runs/axigpio.vcd")
        cmd(["make", "clean"])
        require(not (work / "build").exists(), "Build directory still present")
        return FULL

    check_upstream(cmd(["make", "sim"], 2 if fault else 0), fault)
    print("Upstream mutation detected in TEST 7" if fault else
          "Upstream 9 scenarios, 856 checks passed, 0 AXI4-Lite errors")
    cmd(["iverilog", "-g2012", "-Wall", "-s", "probes", "-o", "probes.vvp", *RTL, "probes.sv"])
    for test in (["collision"] if fault else MARKERS):
        out = cmd(["vvp", "-N", "probes.vvp", "+" + test], 1 if fault else 0)
        if test == "collision":
            check_collision(out, fault)
        if not fault:
            require(out.count(MARKERS[test]) == 1 and out.count("$finish called at") == 1,
                    "Missing probe summary " + test)
            print(MARKERS[test])
    return DETECTED if fault else SUMMARY


def publish(source, dest):
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix="export-") as temp:
        stage = Path(temp) / dest.name
        stage.write_bytes(source.read_bytes())
        stage.replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["axigpio"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fault", action="store_true")
    mode.add_argument("--all", action="store_true", help="Also supports the optional upstream tools, see README.md")
    args = parser.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "-B", "-s", "run.py", *sys.argv[1:]], cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    suffix = ".fault" if args.fault else ".all" if args.all else ""
    dest = runs / f"axigpio{suffix}.log"
    with tempfile.TemporaryDirectory(dir=runs, prefix="gpio-") as path:
        tmp = Path(path) / "run.log"
        with tmp.open("w", encoding="utf-8") as log:
            try:
                # Keep every Make input and build timestamp on one Linux filesystem.
                # Only stage the final records on the Windows mount for atomic replacement.
                with tempfile.TemporaryDirectory(prefix="axigpio-", dir="/tmp") as build:
                    status = run(Path(build), log, args.fault, args.all)
            except Exception as exc:
                status = "FAIL axigpio | " + str(exc)
            print(status, file=log)
        tmp.replace(dest)
    if status.startswith("FAIL"):
        print(dest.read_text(encoding="utf-8")[-1500:], file=sys.stderr)
        return 1
    print(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
