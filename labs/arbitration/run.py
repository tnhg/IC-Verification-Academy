"""Run Rivoryxa's original round-robin CI, then a three-lane port-level checker."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
RTL = "rtl/round_robin_arbiter.sv"
TB = "tb/arbiter_tb.sv"
MUTANT = "rtl/fixed_priority_mutant.sv"
ORIGINAL = "next_priority <= index_of_grant(grant) + 1'b1;"
FAULT = "next_priority <= next_priority + 1'b1;"
ERROR = "GRANT_MISMATCH step=1 req=111 accept=0 expected=100 got=010"
PASS = "PASS rr | 15 upstream configurations + 3 port checks = 18 tests | 0 failed"
DETECTED = "DETECTED rr | " + ERROR
WIDTHS, SEEDS = [1, 2, 3, 4, 7], [1, 17, 2026]
MUTANT_CASE = "mutant_starvation_w4_s17"
MATRIX = [(f"correct_w{w}_s{s}", w, s) for w in WIDTHS for s in SEEDS]
COMPILE = ["iverilog", "-g2012", "-Wall", "-s", "rr_probe", "-o", "probe.vvp", RTL, "rr_probe.sv"]
MOCK = "ERROR missing required tool(s): iverilog, vvp"
EXPECTED_NEGATIVE = [
    "ASSERT_FAIL test=persistent_requester_bound width=4 seed=17 message=STARVATION: persistent requester missed bound of WIDTH accepted grants",
    "TEST_RESULT FAIL test=persistent_requester_bound width=4 seed=17 failures=1",
    "FATAL: tb/arbiter_tb.sv:154: verification failed",
    "       Time: 56000 Scope: arbiter_tb",
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


# Check before invoking the original Makefile or any upstream Python code.
manifest = (ROOT / "source.json").read_bytes()
require(sha(manifest) == "fdb0a333590aa021df347fca74fde4bf9f3f51e4c4ee10a2379c411bad9551d1",
        "Source manifest changed")
SOURCE = json.loads(manifest)


def sources(fault):
    result = {}
    for rel, digest in SOURCE["files"].items():
        data = (ROOT / "vendor/rr" / rel).read_bytes()
        require(sha(data) == digest, "Unexpected source change: " + rel)
        result[rel] = data
    if fault:
        require(result[RTL].count(ORIGINAL.encode()) == 1, "Unexpected pointer update")
        result[RTL] = result[RTL].replace(ORIGINAL.encode(), FAULT.encode())
    result["rr_probe.sv"] = (ROOT / "rr_probe.sv").read_bytes()
    return result


def environment(work):
    env = dict(PATH="/usr/bin:/bin", TMPDIR=str(work), HOME=str(work),
               LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1")
    # Resolve the shared simulator from the workspace, independently of cwd.
    iv = next((p / "labs/bonus/.runtime/usr" for p in ROOT.parents
               if (p / "labs/bonus/.runtime/usr/bin/iverilog").is_file()), None)
    if iv:
        folder = work / "bin"
        folder.mkdir()
        for tool, flag in (("iverilog", "-B"), ("vvp", "-M")):
            wrapper = folder / tool
            wrapper.write_text(f'#!/bin/sh\nexec "$IV_BIN/{tool}" {flag} "$IV_LIB" "$@"\n')
            wrapper.chmod(0o755)
        env.update(PATH=f"{folder}:/usr/bin:/bin", IV_BIN=str(iv / "bin"),
                   IV_LIB=str(iv / "lib/x86_64-linux-gnu/ivl"))
    return env


def header(files, fault):
    yield SOURCE["repo"] + " @ " + SOURCE["commit"]
    yield "RTL " + (FAULT if fault else ORIGINAL)
    for rel in (RTL, MUTANT, TB, "tools/run.py", "rr_probe.sv"):
        yield f"SHA256 {sha(files[rel])} {rel}"
    yield "UPSTREAM CI: the missing-tool unit test intentionally prints a mocked ERROR."


def check_make(lines):
    # This single diagnostic is produced by a unittest mocking shutil.which.
    text = "\n".join(lines)
    require(text.count("ERROR") == 1 and
            "test_missing_tool_returns_configuration_error (test_runner.OutcomeEvaluationTests) ... "
            + MOCK + "\nok\n" in text, "Unexpected missing-tool check")
    require(not re.search(r"(?im)warning:|^error|^fatal|^FAIL|^Traceback", text), "CI diagnostic")
    require(len(set(re.findall(r"(?m)^test_\w+ \(test_runner\.OutcomeEvaluationTests\)", text))) == 8
            and re.search(r"\nRan 8 tests in [0-9.]+s\n\nOK\npython3 tools/run.py\n", text),
            "Incomplete runner unit tests")
    expected = [f"PASS {name}: matched expected pass" for name, _, _ in MATRIX]
    expected.append(f"PASS {MUTANT_CASE}: matched named expected failure")
    require([line for line in lines if line.startswith("PASS ")] == expected, "Incomplete CI matrix")


def simulation_lines(name, width, seed):
    if name == MUTANT_CASE:
        return EXPECTED_NEGATIVE
    return [f"TEST_RESULT PASS test=all width={width} seed={seed} accepted={width}"]


def check_ci(work, out, files):
    folder, = (work / "artifacts").iterdir()
    result = json.loads((folder / "summary.json").read_bytes())
    require(result["passed"] and result["config"] == {"widths": WIDTHS, "seeds": SEEDS},
            "Unexpected upstream configuration")
    require(result["source_sha256"] == {k: sha(files[k]) for k in (RTL, MUTANT, TB, "tools/run.py")},
            "Upstream summary used different sources")
    for key in ("iverilog_version", "vvp_version"):
        version = result[key]
        print(version, file=out)
        require("version 11.0 " in version, "Use Icarus Verilog 11.0")
    cases = MATRIX + [(MUTANT_CASE, 4, 17)]
    require(len(result["cases"]) == len(cases), "Unexpected number of simulations")
    for row, (name, width, seed) in zip(result["cases"], cases):
        mutant = name == MUTANT_CASE
        require(row["name"] == name and row["width"] == width and row["seed"] == seed
                and row["mutant"] == mutant and row["passed"]
                and row["test"] == ("persistent_requester_bound" if mutant else "all")
                and row["compile_returncode"] == 0 and row["returncode"] == int(mutant)
                and not row["timeout"] and not row["compile_timeout"], "Bad result: " + name)
        require((folder / name / "compile.log").read_bytes() == b"", "Compiler message: " + name)
        raw = (folder / name / "simulation.log").read_text().replace(str(work) + "/", "")
        if mutant:
            print("UPSTREAM NEGATIVE: one intentional STARVATION failure follows.", file=out)
        print(name, "EXIT", row["returncode"], file=out)
        out.write(raw)
        require(raw.splitlines() == simulation_lines(name, width, seed), "Wrong trace: " + name)


def probe_lines(fault):
    yield "STEP 0 req=010 accept=1 expected=010 got=010"
    if fault:
        yield "STEP 1 req=111 accept=0 expected=100 got=010"
        yield "FATAL: rr_probe.sv:42: " + ERROR
        yield "       Time: 31000 Scope: rr_probe.step"
        return
    yield "STEP 1 req=111 accept=0 expected=100 got=100"
    yield "STEP 2 req=011 accept=0 expected=001 got=001"
    yield "STEP 3 req=111 accept=1 expected=100 got=100"
    yield "STEP 4 req=111 accept=0 expected=001 got=001"
    yield "CHECK sparse PASS steps=5"
    yield "CHECK transitions PASS cases=48"
    yield "STEP 5 req=111 accept=1 expected=001 got=001"
    yield "STEP 6 req=110 accept=1 expected=010 got=010"
    yield "STEP 7 req=101 accept=1 expected=100 got=100"
    yield "CHECK progress PASS cycles=10 accepted=3 target=2"


def simulate(work, out, fault):
    files = sources(fault)
    for rel, data in files.items():
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        # Prevent Makefile clock-skew warnings on shared WSL volumes.
        os.utime(path, (1700000000, 1700000000))
    env = environment(work)

    def command(args, status=0):
        print("$", *args, file=out, flush=True)
        run = subprocess.run(args, cwd=work, env=env, timeout=90, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = run.stdout.replace(str(work) + "/", "")
        out.write(output)
        print("EXIT", run.returncode, file=out, flush=True)
        require(run.returncode == status, "Unexpected exit status for " + " ".join(args))
        return output.splitlines()

    print(datetime.now(timezone.utc).isoformat(), file=out)
    print(*header(files, fault), sep="\n", file=out)
    check_make(command(["make", "test"]))
    check_ci(work, out, files)
    print("CI OK | 8 runner tests | 15 configurations | fixed priority STARVATION detected")
    require(not command(COMPILE), "Unexpected compiler diagnostic")
    probe = command(["vvp", "probe.vvp"], int(fault))
    require(probe == list(probe_lines(fault)), "Unexpected probe outcome")
    print(*probe, sep="\n")
    print(DETECTED if fault else PASS, file=out)
    print(DETECTED if fault else PASS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["rr"])
    parser.add_argument("--fault", action="store_true")
    args = parser.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e",
                                "/usr/bin/python3", "run.py", *sys.argv[1:]], cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs) as tmp:
        log = Path(tmp) / "run.log"
        try:
            with log.open("w", encoding="utf-8") as out:
                simulate(Path(tmp), out, args.fault)
        except Exception as exc:
            print(log.read_text(encoding="utf-8")[-1800:], file=sys.stderr)
            print("FAIL rr |", exc, file=sys.stderr)
            return 1
        finally:
            log.replace(runs / ("rr.fault.log" if args.fault else "rr.log"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
