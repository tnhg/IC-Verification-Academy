"""Verify one-write, one-read RAM with the complete upstream CI test and two matrices."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
# We invoke an upstream shell script. Pin its manifest before using any path.
manifest = (ROOT / "source.json").read_bytes()
if hashlib.sha256(manifest).hexdigest() != "0ee4539bef0a15871c13235028e60310b14517e3a92a6008405b42a3181467ec":
    raise ValueError("Changed source manifest")
SOURCE = json.loads(manifest)
IV = ROOT.parent / "bonus/.runtime/usr"
RTL = "rtl/simple_dual_port_ram.sv"
TB = "tb/tb_simple_dual_port_ram.sv"
MISMATCH = "INIT_MISMATCH wa=4 ra=0 expected=a0 got=a4"
STATUS = {
    "upstream": "OBSERVED ram | original upstream test passed | one timescale warning",
    "normal": "PASS ram | 3 tests | 0 failed | 640 address/enable combinations",
    "fault": "DETECTED ram | " + MISMATCH,
}
LOGS = {"upstream": "ram.upstream.log", "normal": "ram.log", "fault": "ram.fault.log"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources(mode):
    result = {}
    for rel, digest in SOURCE["files"].items():
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise ValueError("Invalid source path")
        data = (ROOT / "vendor/ram" / rel).read_bytes()
        if sha(data) != digest:
            raise ValueError("Changed original file: " + rel)
        result[rel] = data
    if mode != "upstream":
        # No RTL delays. Give the design file the same timescale as the TB.
        directive = result[TB].splitlines()[0]
        if directive != b"`timescale 1ns/1ps":
            raise ValueError("Unexpected TB timescale")
        result[RTL] = directive + b"\n" + result[RTL]
        result["ram_check.sv"] = (ROOT / "ram_check.sv").read_bytes()
    if mode == "fault":
        # Model one shared address decode fault: ignore the top address bit.
        for port in ("read", "write"):
            before = f"memory[{port}_address]".encode()
            after = f"memory[{port}_address % (DEPTH / 2)]".encode()
            if result[RTL].count(before) != 1:
                raise ValueError("Unexpected address expression")
            result[RTL] = result[RTL].replace(before, after)
    return result


def environment(work):
    env = dict(HOME=str(work), TMPDIR=str(work), LANG="C", PATH="/usr/bin:/bin")
    if (IV / "bin/iverilog").is_file():
        # Keep scripts/run_sim.sh intact. Point the tools at the local IVL library.
        wrappers = work / "bin"
        wrappers.mkdir()
        for tool, flag in (("iverilog", "-B"), ("vvp", "-M")):
            script = wrappers / tool
            script.write_text(f'#!/bin/sh\nexec "$IV_BIN/{tool}" {flag} "$IV_LIB" "$@"\n')
            script.chmod(0o755)
        env.update(PATH=f"{wrappers}:/usr/bin:/bin", IV_BIN=str(IV / "bin"),
                   IV_LIB=str(IV / "lib/x86_64-linux-gnu/ivl"))
    return env


def matrix(aw, dw, fault):
    """Expected log, calculated independently from the configured depth and width."""
    n = 1 << aw
    mask = (1 << dw) - 1
    first = 0x15a0 & mask
    digits = (dw + 3) // 4
    old = f"{first:0{digits}x}"
    for addr in range(n):
        word = f"{first + addr:0{digits}x}"
        alias = fault and addr == n // 2
        yield f"INIT wa={addr} wd={word} ra=0 expected={old} got={word if alias else old}"
        if alias:
            yield "FATAL: ram_check.sv:57: " + MISMATCH
            yield "       Time: 551000 Scope: ram_check"
            return
    new = f"{mask ^ first:0{digits}x}"
    other = f"{first + 1:0{digits}x}"
    yield f"EDGE en=0 wa=0 ra=0 wd={new} before={old} after={old}"
    yield f"EDGE en=0 wa=0 ra=1 wd={new} before={other} after={other}"
    yield f"EDGE en=1 wa=0 ra=0 wd={new} before={old} after={new}"
    yield f"EDGE en=1 wa=0 ra=1 wd={old} before={other} after={other}"
    yield (f"PASS RAM words={n} bits={dw} combinations={2*n*n} disabled={n*n} "
           f"same={n} other={n*(n-1)} scan_reads={n*(2+2*n*n)}")


def commands(mode):
    original = ["==> Compiling simple_dual_port_ram"]
    if mode == "upstream":
        original.extend([
            "warning: Some design elements have no explicit time unit and/or",
            "       : time precision. This may cause confusing timing results.",
            "       : Affected design elements are:",
            "       :   -- module simple_dual_port_ram declared here: " + RTL + ":1",
        ])
    original.extend(["==> Running simulation", "PASS: simple_dual_port_ram"])
    yield ["bash", "scripts/run_sim.sh"], original, 0
    if mode == "upstream":
        return
    fault = mode == "fault"
    for aw, dw in ([(3, 8)] if fault else [(3, 8), (4, 13)]):
        yield ["iverilog", "-g2012", "-Wall", "-s", "ram_check", f"-Pram_check.AW={aw}",
               f"-Pram_check.DW={dw}", "-o", "matrix", RTL, "ram_check.sv"], [], 0
        yield ["vvp", "matrix"], list(matrix(aw, dw, fault)), int(fault)


def header(mode, files):
    yield SOURCE["repo"] + " @ " + SOURCE["commit"]
    yield "MODE " + mode
    yield "RTL " + ("original" if mode == "upstream" else "timescale 1ns/1ps")
    if mode == "fault":
        yield "FAULT both ports index modulo (DEPTH / 2)"
    for key in (RTL, TB, "ram_check.sv"):
        if key in files:
            yield f"SHA256 {sha(files[key])} {key}"


def simulate(work, out, mode):
    files = sources(mode)
    for rel, data in files.items():
        target = work / rel
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data)
    env = environment(work)
    print(*header(mode, files), sep="\n", file=out)
    print(datetime.now(timezone.utc).isoformat(), file=out)
    version = subprocess.check_output(["iverilog", "-V"], cwd=work, env=env,
                                      stderr=subprocess.STDOUT, text=True, timeout=10).splitlines()[0]
    print(version, file=out)
    if not version.startswith("Icarus Verilog version 11.0 "):
        raise RuntimeError("Use Icarus 11.0 as described in README.md")
    for args, expected, code in commands(mode):
        print("$", *args, file=out, flush=True)
        run = subprocess.run(args, cwd=work, env=env, text=True, timeout=30,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        # Remove only the random staging prefix from diagnostic file paths.
        output = run.stdout.replace(str(work) + "/", "")
        out.write(output)
        print("EXIT", run.returncode, file=out)
        if run.returncode != code or output.splitlines() != expected:
            raise RuntimeError("Wrong result for " + " ".join(args))
        if output:
            print(output.rstrip())
    print(STATUS[mode], file=out)
    print(STATUS[mode])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["ram"])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fault", action="store_true")
    group.add_argument("--upstream", action="store_true")
    args = parser.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "run.py", *sys.argv[1:]], cwd=ROOT)
    mode = "fault" if args.fault else ("upstream" if args.upstream else "normal")
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs) as tmp:
        work = Path(tmp)
        log = work / "run.log"
        try:
            with log.open("w", encoding="utf-8") as out:
                simulate(work, out, mode)
        except Exception as exc:
            print(log.read_text(encoding="utf-8")[-1500:], file=sys.stderr)
            print("FAIL ram |", exc, file=sys.stderr)
            return 1
        finally:
            log.replace(runs / LOGS[mode])
    return 0


if __name__ == "__main__":
    sys.exit(main())
