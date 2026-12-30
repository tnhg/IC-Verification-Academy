"""Run the upstream traffic controller test and five independent timing configurations."""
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
LABS = next(p / "labs" for p in ROOT.parents if (p / "labs/newrtl").is_dir())
IV = LABS / "newrtl/.runtime/icarus"
RTL = "rtl/traffic_light_controller.v"
TB = "tb/tb_traffic_light_controller.v"
PROBE = "traffic_probe.sv"
BEFORE = b"state       <= ALL_RED_TO_EW;"
AFTER = b"state       <= EW_GREEN;"
VCD = "traffic_light_controller.vcd"
PNG = "traffic_light_controller.png"
WAVE = "docs/waveforms/"
COMPILE = ["iverilog", "-g2012", "-Wall", "-s", "tb_traffic_light_controller",
           "-o", "build/traffic_sim", RTL, TB]
VVP = ["vvp", "build/traffic_sim"]
RENDER = ["bash", "scripts/run_sim.sh"]
VERSIONS = ["Icarus Verilog version 12.0 (stable) ()", "Icarus Verilog runtime version 12.0 (stable) ()"]
# Phase lengths and measured simulation end times in ps. Test the minimum length,
# the default parameters, and each duration as the largest counter requirement.
CONFIGS = {(4, 2, 1): 2047000, (10, 3, 1): 7717000, (1, 1, 1): 467000,
           (2, 1, 4): 1767000, (2, 5, 2): 2627000}
WARNING = [
    "warning: Some design elements have no explicit time unit and/or",
    "       : time precision. This may cause confusing timing results.",
    "       : Affected design elements are:",
    "       :   -- module traffic_light_controller declared here: rtl/traffic_light_controller.v:3"
]
ERROR = "LIGHT_MISMATCH step=7 age=6 expected=100/100 got=100/001"
RESULT = {
    "normal": "PASS traffic | 1 upstream test + 5 timing sweeps = 6 tests | 0 failed",
    "fault": "DETECTED traffic | " + ERROR,
    "full": "PASS traffic | upstream run_sim.sh, 14 phase checks, log, VCD and PNG"
}
LOGS = {mode: "traffic" + ("" if mode == "normal" else "." + mode) + ".log" for mode in RESULT}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


manifest = (ROOT / "source.json").read_bytes()
require(digest(manifest) == "4d29be5a00cc33f3da7fd2ccd51b0ee2fb734a0f1ad38e17c258161c90e93e1a",
        "Source manifest changed")
META = json.loads(manifest)


def sources(fault):
    files = {}
    for name, checksum in META["files"].items():
        data = (ROOT / "vendor/traffic" / name).read_bytes()
        require(digest(data) == checksum, "Changed upstream file: " + name)
        files[name] = data
    if fault:
        require(files[RTL].count(BEFORE) == 1, "Expected one transition into ALL_RED_TO_EW")
        files[RTL] = files[RTL].replace(BEFORE, AFTER)
    files[PROBE] = (ROOT / PROBE).read_bytes()
    return files


def header(files, mode):
    yield META["repo"] + " @ " + META["commit"]
    yield "MODE " + mode
    for key in [RTL, TB, PROBE, "scripts/run_sim.sh", "scripts/render_waveform.py"]:
        yield f"SHA256 {digest(files[key])} {key}"
    if mode == "fault":
        yield "SCRATCH ONLY: NS_YELLOW -> EW_GREEN (skip ALL_RED_TO_EW)"
    yield from VERSIONS
    yield "Upstream -Wall diagnostic expected only for the untimed RTL module."


def upstream(fault):
    yield "VCD info: dumpfile build/traffic_light_controller.vcd opened for output."
    if fault:
        yield "FAIL at 77000: NS=100 EW=001 expected NS=100 EW=100"
        yield f"FATAL: {TB}:40:"
        yield "       Time: 77000  Scope: tb_traffic_light_controller.expect_cycles"
    else:
        yield "PASS: 14 phase checks completed"
        yield f"{TB}:80: $finish called at 157000 (1ps)"


def probe_rows(config, fault):
    g, y, r = config
    half = ["001"] * g + ["010"] * y + ["100"] * r
    period = len(half) * 2
    pairs = [x + "/100" for x in half] + ["100/" + x for x in half]
    yield f"CONFIG green={g} yellow={y} all_red={r} period={period}"
    for i, expected in enumerate(pairs + pairs[:1]):
        ns = 21 if i == 0 else 17 + 10*i
        got = "100/001" if fault and i == 6 else expected
        yield f"STEP {i+1} ns={ns} expected={expected} got={got}"
        if expected != got:
            yield "FATAL: traffic_probe.sv:25: " + ERROR
            yield "       Time: 77000  Scope: traffic_probe.check_lights"
            return
    yield f"CYCLE PASS samples={period*3+1} periods=3"
    yield f"RESET PASS positions={period} green_boundary={g}"
    yield f"traffic_probe.sv:80: $finish called at {CONFIGS[config]} (1ps)"


def jobs(mode):
    fault = mode == "fault"
    if mode == "full":
        render = ["Waveform image written: " + WAVE + PNG, "Waveform, VCD and log saved in docs/waveforms/."]
        yield RENDER, 0, WARNING + list(upstream(False)) + render
        return
    yield COMPILE, 0, WARNING
    yield VVP, int(fault), list(upstream(fault))
    for config in CONFIGS:
        options = [f"-Ptraffic_probe.{key}={n}" for key, n in zip("GYR", config)]
        yield ["iverilog", "-g2012", "-s", "traffic_probe", *options, "-o", "probe.vvp", RTL, PROBE], 0, []
        yield ["vvp", "probe.vvp"], int(fault), list(probe_rows(config, fault))
        if fault:
            return


def vcd_digest(data):
    # The only allowed run-to-run difference is the creation date.
    require(data.startswith(b"$date\n") and b"$end\n$version\n" in data, "Bad VCD header")
    return digest(data.split(b"$end", 1)[1])


def expected_vcd(files, fault):
    return ("40f6a18277853caed59e800e0cc72cdc72f00d0fbc672a54028406a38bcc775f"
            if fault else vcd_digest(files[WAVE + VCD]))


def verify_transcript(text, mode):
    rows = text.splitlines()
    require(datetime.fromisoformat(rows.pop(0)).tzinfo is not None, "Missing UTC date")
    files = sources(mode == "fault")
    expected = list(header(files, mode))
    for command, code, messages in jobs(mode):
        expected += ["$ " + " ".join(command), *messages, "EXIT " + str(code)]
    expected.append("VCD without date SHA256 " + expected_vcd(files, mode == "fault"))
    if mode == "full":
        require(re.fullmatch(r"PNG [1-9]\d+x[1-9]\d+ SHA256 [a-f0-9]{64}", rows[-2]), "Bad PNG record")
        expected.append(rows[-2])
    require(rows == expected + [RESULT[mode]], "Wrong transcript for " + mode)


def prepare(work, files):
    for rel, data in files.items():
        # Generated artifacts from the snapshot must not satisfy a fresh build.
        if rel.startswith(WAVE) and rel.endswith((".png", ".vcd", ".log")):
            continue
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (work / "build").mkdir()
    (work / "bin").mkdir()
    require((IV / "bin/iverilog").is_file(), "Missing shared Icarus 12.0. See README.md")
    env = dict(PATH=f"{work}/bin:/usr/bin:/bin", HOME=str(work), TMPDIR=str(work), LANG="C.UTF-8",
               LD_LIBRARY_PATH=str(IV / "lib"), MPLCONFIGDIR=str(work / "plot-cache"),
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONPATH=str(ROOT / ".runtime/plot"))
    for tool, flag, expected in zip(["iverilog", "vvp"], ["-B", "-M"], VERSIONS):
        # Only locate the libraries. The upstream script and HDL are unchanged.
        wrapper = work / "bin" / tool
        argv = [str(IV / "bin" / tool), flag, str(IV / "lib/ivl")]
        wrapper.write_text("#!/bin/sh\nexec " + shlex.join(argv) + ' "$@"\n')
        wrapper.chmod(0o755)
        out = subprocess.check_output([tool, "-V"], cwd=work, env=env, text=True, timeout=15,
                                      stderr=subprocess.STDOUT)
        require(out.splitlines()[0] == expected and "Unable" not in out, "Tool mismatch: " + tool)
    return env


def run(work, log, mode):
    fault = mode == "fault"
    files = sources(fault)
    env = prepare(work, files)
    print(datetime.now(timezone.utc).isoformat(), *header(files, mode), sep="\n", file=log)
    for command, code, messages in jobs(mode):
        print("$", *command, file=log, flush=True)
        p = subprocess.run(command, cwd=work, env=env, text=True, timeout=100 if mode == "full" else 20,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = [s.replace(str(work) + "/", "").rstrip() for s in p.stdout.splitlines()]
        for row in output:
            print(row, file=log)
        print("EXIT", p.returncode, file=log, flush=True)
        require(p.returncode == code and output == messages, "Unexpected result from " + command[0])
        for row in output:
            if row.startswith(("PASS:", "CONFIG ", "CYCLE PASS", "RESET PASS", "FAIL at", "FATAL:")):
                print(row)
    wave = (work / "build" / VCD).read_bytes()
    checksum = vcd_digest(wave)
    require(checksum == expected_vcd(files, fault), "Unexpected VCD transitions")
    print("VCD without date SHA256", checksum, file=log)
    if mode == "full":
        folder = work / WAVE
        require((folder / VCD).read_bytes() == wave and
                (folder / "simulation.log").read_text().splitlines() == list(upstream(False)),
                "Upstream script did not copy the simulation log or VCD")
        image = (folder / PNG).read_bytes()
        width, height = [int.from_bytes(image[i:i+4], "big") for i in (16, 20)]
        require(image.startswith(b"\x89PNG\r\n\x1a\n") and image.endswith(b"IEND\xaeB\x60\x82")
                and width > 1000 and height > 400, "Bad waveform PNG")
        print(f"PNG {width}x{height} SHA256 {digest(image)}", file=log)
        (ROOT / ".runs/traffic.png").write_bytes(image)
    (ROOT / ".runs" / ("traffic.fault.vcd" if fault else "traffic.vcd")).write_bytes(wave)
    print(RESULT[mode], file=log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["traffic"])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--fault", action="store_true")
    choice.add_argument("--full", action="store_true", help="Reproduce upstream script including PNG")
    args = parser.parse_args()
    if os.name == "nt":
        return subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e",
                                "/usr/bin/python3", "run.py", *sys.argv[1:]], cwd=ROOT)
    mode = "fault" if args.fault else "full" if args.full else "normal"
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs) as tmp:
        log = Path(tmp) / "run.log"
        try:
            with log.open("w", encoding="utf-8") as stream:
                run(Path(tmp), stream, mode)
            verify_transcript(log.read_text(encoding="utf-8"), mode)
        except Exception as exc:
            print(log.read_text(encoding="utf-8")[-1800:], file=sys.stderr)
            print("FAIL traffic |", exc, file=sys.stderr)
            return 1
        finally:
            log.replace(runs / LOGS[mode])
    print(RESULT[mode])
    return 0


if __name__ == "__main__":
    sys.exit(main())
