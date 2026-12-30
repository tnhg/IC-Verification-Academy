"""Test all four 1111 detectors, one seq_detect top at a time."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
TARGETS = {
    "moore_overlap": "moore_val",
    "moore_nonoverlap": "moore_val_non_overlapping",
    "mealy_overlap": "mealy_val",
    "mealy_nonoverlap": "mealy_val_non_overlapping",
}
STIMULUS = "010011100110111001101111001111111100"
ORIGINAL = "S4: next_state = i_data ? S4 : S0;"
FAULT = "S4: next_state = i_data ? S1 : S0;"
ERROR = "DETECT_MISMATCH position=5 run=5 expected=1 got=0"
RESULT = {
    "normal": "PASS seqdet | 4 corrected cocotb tests + 4 port sweeps = 8 tests | 0 failed",
    "fault": "DETECTED seqdet | " + ERROR,
    "upstream": "BASELINE seqdet | original cocotb 1 pass, 3 false rejections | excluded from score",
}
BASE = ["iverilog", "-g2012", "-DDISABLE_WAVES"]
COCO = ["vvp", "-m", "libcocotbvpi_icarus", "seq.vvp"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return sha256(data).hexdigest()


manifest = (ROOT / "source.json").read_bytes()
require(sha(manifest) == "bfb634c8e7810927e7e8d0b066dda3bb7d6199c317fdbdfb360babddee1cea4b",
        "Source manifest changed")
SOURCE = json.loads(manifest)


def sequence(bits, overlap):
    """Return one aligned answer per bit using a four-bit sliding window."""
    history = ""
    for bit in bits:
        history = (history + bit)[-4:]
        hit = history == "1111"
        yield "1" if hit else "0"
        if hit and not overlap:
            history = ""


def vector(name):
    aligned = "".join(sequence(STIMULUS, name.endswith("_overlap")))
    # The upstream TB drives just AFTER rising and samples on falling.
    return ("0" + aligned[:-1]) if name.startswith("moore") else aligned


def sources():
    result = {}
    for rel, digest in SOURCE["files"].items():
        data = (ROOT / "vendor/seqdet" / rel).read_bytes()
        require(sha(data) == digest, "Source changed: " + rel)
        result[rel] = data
    tb = result["tb/test_seq_detector.py"].decode()
    for var, expected in [("data_in", STIMULUS)] + [(v, vector(k)) for k, v in TARGETS.items()]:
        require(tb.count(f'{var} = "{expected}"') == 1, "Unexpected test vector: " + var)
    result["probe.sv"] = (ROOT / "probe.sv").read_bytes()
    return result


def revised(tb, name):
    # Select ONE answer from the requested compile target before any simulation.
    # Keep all test stimuli, sample times, hints and assertion failure lines.
    original = ('    # Use this if you\'re implementing Moore state-machine\n'
                '    if data_out == moore_val:\n'
                '        cocotb.log.info(f"detected in next cycle")')
    key = TARGETS[name]
    replacement = (f'    cocotb.log.info(f"COMPARE target={name} expected={{{key}}} got={{data_out}}")\n'
                   f'    if data_out == {key}:\n'
                   f'        cocotb.log.info("matched {name}")')
    require(tb.count(original.encode()) == 1, "Final comparison changed")
    return tb.replace(original.encode(), replacement.encode())


def inputs(files, name, mode):
    rtl = files[f"rtl/{name}.sv"]
    tb = files["tb/test_seq_detector.py"]
    if mode == "fault":
        require(name == "moore_overlap" and rtl.count(ORIGINAL.encode()) == 1, "Wrong mutant")
        rtl = rtl.replace(ORIGINAL.encode(), FAULT.encode())
        require(rtl == files["rtl/moore_nonoverlap.sv"], "Mutant should lose overlap only")
    return {f"{name}.sv": rtl,
            "units.sv": b"`timescale 1ns/1ps\n",
            "test_seq_detector.py": tb if mode == "upstream" else revised(tb, name),
            "probe.sv": files["probe.sv"]}


def compile_for(name, probe):
    if not probe:
        return BASE + ["-s", "seq_detect", "-o", "seq.vvp", "units.sv", name + ".sv"]
    return BASE + ["-s", "probe", "-Pprobe.MOORE=" + str(int(name.startswith("moore"))),
                   "-Pprobe.OVERLAP=" + str(int(name.endswith("_overlap"))),
                   "-o", "probe.vvp", "units.sv", name + ".sv", "probe.sv"]


def check_cocotb(name, mode, text, xml):
    fault = mode == "fault"
    raw = mode == "upstream"
    reject = fault or (raw and name != "moore_overlap")
    observed = "moore_nonoverlap" if fault else name
    family = "Moore" if observed.startswith("moore") else "Mealy"
    policy = "overlapping" if observed.endswith("_overlap") else "non-overlapping"
    markers = [
        "Running on Icarus Verilog version 11.0 (stable)",
        "Running tests with cocotb v1.9.2 ",
        "Seeding Python random module with supplied seed 73",
        "Found test test_seq_detector.test_seq_detect",
        f"Hint: {family} FSM detected with {policy} sequence",
        "test_seq_detect " + ("failed" if reject else "passed"),
        f"TESTS=1 PASS={int(not reject)} FAIL={int(reject)} SKIP=0",
    ]
    if not raw:
        expected, got = re.findall(rf"COMPARE target={name} expected=([01]+) got=([01]+)$",
                                   text, flags=re.MULTILINE)[0]
        require(expected == vector(name) and got == vector(observed), "Incorrect output vector")
    if reject:
        markers += [f"not detected, data_out = {vector(observed)}, data_in = {STIMULUS}",
                    'File "test_seq_detector.py", line 60, in test_seq_detect',
                    "AssertionError: assert False"]
    else:
        markers.append("detected in next cycle" if raw else "matched " + name)
    require(all(text.count(s) == 1 for s in markers), "Unexpected cocotb output: " + name)
    require(text.count("TESTS=") == text.count("Hint:") == 1
            and text.count("COMPARE target=") == int(not raw)
            and text.count("Traceback") == text.count("AssertionError") == int(reject)
            and not re.search(r"(?i)\b(?:warnings?|error|critical|fatal)\b", text),
            "Unexpected diagnostic: " + name)
    suite, = ET.fromstring(xml)
    seed, case = suite
    require(seed.tag == "property" and seed.attrib == {"name": "random_seed", "value": "73"}
            and case.tag == "testcase" and case.get("name") == "test_seq_detect"
            and case.get("classname") == "test_seq_detector" and case.get("file") == "test_seq_detector.py"
            and case.get("sim_time_ns") == ("37.501" if reject else "38.501")
            and [child.tag for child in case] == (["failure"] if reject else []),
            "Unexpected cocotb XML: " + name)
    if reject:
        require(case[0].get("message") == "Test failed with RANDOM_SEED=73", "Wrong failure")
    if fault:
        for i, (a, b) in enumerate(zip(expected, got), 1):
            if a != b:
                return f"COCOTB_MISMATCH sample={i} expected={a} got={b}"
        raise ValueError("Missing fault")


def probe_lines(name, fault):
    moore, overlap = name.startswith("moore"), name.endswith("_overlap")
    yield f"MODE moore={int(moore)} overlap={int(overlap)}"
    prev = "0"
    for i, want in enumerate(sequence("111111110", overlap), 1):
        before = prev if moore else want
        got = "0" if fault and i == 5 else want
        yield f"BIT position={i} in={int(i <= 8)} before={before} expected={want} got={got}"
        if want != got:
            yield "FATAL: probe.sv:42: " + ERROR
            yield "       Time: 26000 Scope: probe.feed"
            return
        prev = want
    yield "RESET PASS output_was_high=1 interrupted_run=3"
    hits = sum(bit == "1" for word in range(1024) for bit in sequence(f"{word:010b}", overlap))
    yield f"SWEEP PASS words=1024 bits=10240 hits={hits}"


def header(mode):
    yield SOURCE["repo"] + " @ " + SOURCE["commit"]
    yield "MODE " + mode
    yield "RTL " + (FAULT if mode == "fault" else ORIGINAL) + " [moore_overlap]"
    yield "TB " + ("unmodified, baseline only" if mode == "upstream"
                   else "teaching revision: one expected vector per compile target")


def run_cases(mode):
    files = sources()
    for name in (["moore_overlap"] if mode == "fault" else TARGETS):
        yield name, inputs(files, name, mode)


def case_header(name, data):
    yield "TARGET " + name
    for path, contents in data.items():
        yield "SHA256 " + sha(contents) + " " + path
    yield "$ " + " ".join(compile_for(name, False))
    yield "EXIT 0"
    yield "$ " + " ".join(COCO)


def tail(name, mode):
    if mode == "fault":
        yield "COCOTB_MISMATCH sample=32 expected=1 got=0"
    if mode != "upstream":
        yield "$ " + " ".join(compile_for(name, True))
        yield "EXIT 0"
        yield "$ vvp probe.vvp"
        yield from probe_lines(name, mode == "fault")
        yield "EXIT " + str(int(mode == "fault"))


def verify_transcript(text, mode):
    rows = text.splitlines()
    require(datetime.fromisoformat(rows.pop(0)).tzinfo is not None, "Missing timestamp")

    def expect(lines):
        expected = list(lines)
        require(rows[:len(expected)] == expected, "Wrong trace near " + str(rows[:1]))
        del rows[:len(expected)]

    expect(header(mode))
    for name, data in run_cases(mode):
        expect(case_header(name, data))
        stop = rows.index("EXIT 0")
        end = rows.index("</testsuites>") + 1
        check_cocotb(name, mode, "\n".join(rows[:stop]), "\n".join(rows[stop+1:end]))
        del rows[:end]
        expect(tail(name, mode))
    require(rows == [RESULT[mode]], "Wrong verdict")


def simulate(tmp, mode, out):
    labs = next(p / "labs" for p in ROOT.parents if (p / "labs/bonus").is_dir())
    iv = labs / "bonus/.runtime/usr"
    ivl = iv / "lib/x86_64-linux-gnu/ivl"
    venv = labs / "rtl/.venv"
    cocotb = venv / "lib/python3.8/site-packages/cocotb/libs"
    require((iv / "bin/iverilog").is_file() and cocotb.is_dir(),
            "Requires labs/bonus/setup.sh and labs/rtl/setup.sh")

    def invoke(args, code=0):
        print("$", *args, file=out, flush=True)
        exe, rest = args[0], args[1:]
        options = ["-B" if exe == "iverilog" else "-M", ivl]
        if args == COCO:
            options += ["-M", cocotb]
        proc = subprocess.run([iv / "bin" / exe] + options + rest, cwd=work, env=env, timeout=30,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = proc.stdout.replace(str(work) + "/", "").replace(str(venv), "<venv>")
        out.write(text)
        print("EXIT", proc.returncode, file=out, flush=True)
        require(proc.returncode == code, "Unexpected exit status for " + exe)
        if exe == "iverilog":
            require(not text, "Compiler diagnostic")
        return text

    print(datetime.now(timezone.utc).isoformat(), *header(mode), sep="\n", file=out)
    for name, data in run_cases(mode):
        work = tmp / name
        work.mkdir()
        env = dict(PATH=f"{venv}/bin:/usr/bin:/bin", TMPDIR=str(work), HOME=str(work),
                   LANG="C.UTF-8", VIRTUAL_ENV=str(venv), PYTHONPATH=str(work),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONHASHSEED="0",
                   LIBPYTHON_LOC="/usr/lib/x86_64-linux-gnu/libpython3.8.so.1.0",
                   TOPLEVEL="seq_detect", TOPLEVEL_LANG="verilog", COCOTB_ANSI_OUTPUT="0",
                   MODULE="test_seq_detector", RANDOM_SEED="73")
        for path, contents in data.items():
            (work / path).write_bytes(contents)
        print("TARGET", name, file=out)
        for path, contents in data.items():
            print("SHA256", sha(contents), path, file=out)
        invoke(compile_for(name, False))
        output = invoke(COCO)
        xml = (work / "results.xml").read_text().replace(str(work) + "/", "")
        out.write(xml)
        marker = check_cocotb(name, mode, output, xml)
        print(name, re.search(r"TESTS=1 PASS=. FAIL=. SKIP=0", output).group())
        if mode == "fault":
            print(marker, file=out)
            print(marker)
        if mode != "upstream":
            invoke(compile_for(name, True))
            probe = invoke(["vvp", "probe.vvp"], int(mode == "fault"))
            require(probe.splitlines() == list(probe_lines(name, mode == "fault")), "Probe mismatch")
            print(probe.rstrip() if mode == "fault" else probe.splitlines()[-1])
    print(RESULT[mode], file=out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["seqdet"])
    mode_args = parser.add_mutually_exclusive_group()
    mode_args.add_argument("--fault", action="store_true")
    mode_args.add_argument("--upstream", action="store_true", help="Reproduce all original verdicts")
    args = parser.parse_args()
    mode = "fault" if args.fault else "upstream" if args.upstream else "normal"
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3",
                                "run.py", *sys.argv[1:]], cwd=ROOT)
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs) as folder:
        log = Path(folder) / "run.log"
        try:
            with log.open("w", encoding="utf-8") as out:
                simulate(Path(folder), mode, out)
            verify_transcript(log.read_text(encoding="utf-8"), mode)
        except Exception as exc:
            print(log.read_text(encoding="utf-8")[-1800:], file=sys.stderr)
            print("FAIL seqdet |", exc, file=sys.stderr)
            return 1
        finally:
            log.replace(runs / ("seqdet.log" if mode == "normal" else f"seqdet.{mode}.log"))
    print(RESULT[mode])
    return 0


if __name__ == "__main__":
    sys.exit(main())
