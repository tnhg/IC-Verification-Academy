"""Replay one or all concurrent assertion labs in isolated XSim snapshots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = HERE / ".build"
SIGNALS = {
    "same-cycle": ["req", "ack"],
    "next-cycle": ["req", "ack"],
    "backpressure": ["valid", "ready", "data"],
    "reset-guard": ["rst_n", "req", "ack"],
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def cases():
    entries = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    require([e["id"] for e in entries] == list(SIGNALS), "Missing or duplicate lab")
    require(entries[0]["rows"] == entries[1]["rows"], "Timing pair must share fault samples")
    for e in entries:
        name = e["id"]
        require(e["signals"] == SIGNALS[name], f"Wrong signal order for {name}")
        for key, target in [("source", f"src/{name}.sv"), ("log", f"logs/{name}.log"),
                            ("faultLog", f"logs/{name}.fault.log")]:
            require(e[key] == "labs/assertions/" + target, f"Unexpected {key}")
        require(all(e[k].strip() for k in ["title", "summary", "explanation", "tip", "repair"]),
                f"Incomplete lesson for {name}")
        require(len(e["rows"]) == len(e["goodRows"]) and
                sum(a != b for x, y in zip(e["rows"], e["goodRows"]) for a, b in zip(x, y)) == 1,
                f"{name} must change just one signal on one edge")
    return entries


def predict(e, fault):
    """Tiny independent model for these four traces, not a general SVA evaluator."""
    rows = e["rows" if fault else "goodRows"]
    samples = []
    for row in rows:
        require(len(row) == len(e["signals"]), "Incorrect sample width")
        item = dict(zip(e["signals"], row))
        for key, val in item.items():
            require(type(val) is int and 0 <= val <= (255 if key == "data" else 1),
                    f"Invalid {key} sample")
        samples.append(item)

    starts, aborted, events = [], [], []
    for start, now in enumerate(samples, 1):
        if e["id"] == "backpressure":
            triggered = now["valid"] and not now["ready"]
        else:
            triggered = now.get("rst_n", 1) and now["req"]
        if not triggered:
            continue
        starts.append(start)
        end = start if e["id"] == "same-cycle" else start + 1
        require(end <= len(samples), "Unresolved check at end of simulation")
        due = samples[end-1]
        if not due.get("rst_n", 1):  # reset changes only at falling edges
            aborted.append(start)
            continue
        if e["id"] == "backpressure":
            ok = due["valid"] and due["data"] == now["data"]
        else:
            ok = due["ack"]
        events.append((start, end, "HIT" if ok else "VIOLATION"))
    require(events and any(v == "HIT" for _, _, v in events), "No successful non-vacuous check")
    require(starts == e["triggerCycles"] and aborted == e["abortedCycles"], "Trigger mismatch")
    require([end for _, end, _ in events] == e["checkCycles"], "Unexpected check cycles")
    failures = [end for _, end, v in events if v == "VIOLATION"]
    require(failures == ([e["failCycle"]] if fault else []), f"Wrong failures {failures}")
    return samples, events


def commands(fault):
    plus = ["-testplusarg", "FAULT"] if fault else []
    return [
        ["xvlog", "-sv", "experiment.sv"],
        ["xelab", "-timescale", "1ns/1ps", "-mt", "off", "experiment", "-s", "sim"],
        ["xsim", "sim", "-sv_seed", "1", *plus, "-runall"],
    ]


def header(e, path):
    return f"SHA256 {hashlib.sha256(path.read_bytes()).hexdigest()} {e['source']}"


def verify(e, fault, log):
    samples, events = predict(e, fault)
    src = ROOT / e["source"]
    statement = f"{e['label']}: assert property ({e['property']})"
    lines = src.read_text(encoding="utf-8").splitlines()
    numbers = [n for n, line in enumerate(lines, 1) if line.strip() == statement]
    require(len(numbers) == 1, "Displayed assertion and source disagree")
    require(log.startswith(header(e, src) + "\n"), "Source has changed")
    require(re.findall(r"^\$ (.*)$", log, re.M) == [" ".join(cmd) for cmd in commands(fault)],
            "Wrong simulator invocation")
    require(not re.search(r"^\s*(?:CRITICAL WARNING|WARNING|ERROR|FATAL):", log, re.M | re.I),
            "Simulator warning or error")
    require(re.findall(r"^EXIT (\d+)$", log, re.M) == ["0"] * 3, "Tool exit status")
    require("Built simulation snapshot sim" in log, "Missing elaboration")
    run = log.split("\n$ xsim ", 1)[1]
    require(re.findall(r"^\$finish called at time\s*:\s*(\d+) ns", run, re.M)
            == [str(10 * len(samples))], "Missing or early finish")
    # Compare every sample and action in order, not only the first failure.
    expected = [f"MODE fault={int(fault)}"]
    stamps = []
    for cycle, sample in enumerate(samples, 1):
        ns = 10 * cycle - 5
        values = " ".join(f"{s}={v}" for s, v in sample.items())
        expected.append(f"SAMPLE cycle={cycle} ns={ns} {values}")
        for start, end, action in events:
            if cycle == end:
                expected.append(f"{action} {e['label']} cycle={cycle} ns={ns}")
                stamps.append((str(ns), str(10 * start - 5), str(numbers[0])))
    observed = re.findall(r"^(?:MODE|SAMPLE|HIT|VIOLATION)\b.*$", run, re.M)
    require(expected == observed, f"Unexpected waveform or assertion result: {observed}")
    times = re.findall(r"^Time: (\d+) ns Started: (\d+) ns Scope: /experiment File: "
                       r".*experiment\.sv Line:\s*(\d+)\s*$", run, re.M)
    require(times == stamps, f"Wrong XSim action time, start time or source line: {times}")
    return [line for line in observed if line.startswith(("HIT ", "VIOLATION "))]


def simulate(e, fault, record):
    archive = ROOT / e["faultLog" if fault else "log"]
    latest = BUILD / archive.name
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix=e["id"] + "-") as work:
        target = Path(work) / "experiment.sv"
        shutil.copyfile(ROOT / e["source"], target)
        transcript = Path(work) / "run.log"
        try:
            with transcript.open("w", encoding="utf-8", newline="\n") as out:
                print(header(e, target), file=out)
                for cmd in commands(fault):
                    tool = shutil.which(cmd[0])
                    if not tool:
                        raise RuntimeError(f"Missing {cmd[0]}. Add Vivado 2023.2 bin to PATH.")
                    print("\n$ " + " ".join(cmd), file=out, flush=True)
                    result = subprocess.run(
                        [tool, *cmd[1:]], cwd=work, env=env, timeout=90,
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    print(result.stdout.decode("utf-8", "backslashreplace").replace("\r\n", "\n"),
                          file=out)
                    print(f"EXIT {result.returncode}", file=out)
                    require(result.returncode == 0, f"{cmd[0]} failed. See {latest}")
            actions = verify(e, fault, transcript.read_text(encoding="utf-8"))
            if record:
                copy = Path(work) / "archive.log"
                shutil.copyfile(transcript, copy)
                copy.replace(archive)
        finally:
            transcript.replace(latest)
    verdict = "DETECTED" if fault else "PASS"
    details = e["explanation"] if fault else e["repair"]
    return "\n".join([f"{verdict} {e['id']} checks={len(actions)} failures={int(fault)}",
                      *actions, details])


def main():
    entries = cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=["all", *SIGNALS])
    parser.add_argument("--fault", action="store_true", help="Inject one deliberate violation")
    parser.add_argument("--record", action="store_true", help="Replace only verified archives")
    args = parser.parse_args()
    selected = [e for e in entries if args.id in ("all", e["id"])]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for output in pool.map(lambda e: simulate(e, args.fault, args.record), selected):
            print(output, flush=True)


if __name__ == "__main__":
    main()
