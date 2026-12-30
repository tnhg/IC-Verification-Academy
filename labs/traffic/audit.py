"""Check pinned files, event traces, the exact failed step and newly generated waves."""
import json

import first_check
from run import ROOT, LOGS, META, VCD, WAVE, digest, require, verify_transcript, vcd_digest


def archives():
    files = {"first_check.py", "first_check.sv", "logs/first_check.log",
             "source.json", "run.py", "traffic_probe.sv", "plot-requirements.txt", "setup_plot.sh",
             "logs/traffic.vcd", "logs/traffic.fault.vcd", "logs/traffic.png",
             *("logs/" + name for name in LOGS.values())}
    evidence = json.loads((ROOT / "evidence.json").read_bytes())
    require(set(evidence) == files, "Incomplete evidence manifest")
    for rel, checksum in evidence.items():
        require(digest((ROOT / rel).read_bytes()) == checksum, "Changed evidence: " + rel)
    require(len(META["files"]) == 14, "Incomplete source tree")
    for mode, name in LOGS.items():
        text = (ROOT / "logs" / name).read_text(encoding="utf-8")
        verify_transcript(text, mode)
        path = ROOT / "logs" / ("traffic.fault.vcd" if mode == "fault" else "traffic.vcd")
        wave = path.read_bytes()
        require("VCD without date SHA256 " + vcd_digest(wave) in text, "Wrong VCD")
        if mode == "full":
            original = (ROOT / "vendor/traffic" / WAVE / VCD).read_bytes()
            require(vcd_digest(wave) == vcd_digest(original), "Upstream VCD differs")
            image = (ROOT / "logs/traffic.png").read_bytes()
            width, height = [int.from_bytes(image[i:i+4], "big") for i in (16, 20)]
            require(width > 1000 and height > 400 and f"PNG {width}x{height} SHA256 {digest(image)}" in text,
                    "Rendering does not match the archived run")


def audit():
    archives()
    first_check.verify((ROOT / first_check.LOG).read_text(encoding='utf8'))
    print('OK FIRST CHECK: 4 RTL runs, 28 samples, all 32 alarm results')
    item, = json.loads((ROOT / "index.json").read_bytes())
    expected = dict(id="traffic", repo=META["repo"], commit=META["commit"], license="MIT",
                    command="python labs/traffic/run.py traffic", passed=6, log="logs/traffic.log")
    for key, value in expected.items():
        require(item[key] == value, "Index mismatch: " + key)
    for entry in item["files"]:
        path = (ROOT / entry["path"]).resolve()
        require(ROOT in path.parents and path.is_file(), "Missing file: " + entry["path"])
    print("OK TRAFFIC: 14 pinned files, upstream TB plus 5 sweeps, 80 restart positions, "
          "fault detected twice at 77 ns, matching VCD and PNG evidence")


if __name__ == "__main__":
    audit()
