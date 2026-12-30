"""Verify archived traces, source digests and the corrected-testbench disclosure."""
import json

from run import ROOT, SOURCE, require, sha, verify_transcript


LOGS = {"normal": "logs/seqdet.log", "fault": "logs/seqdet.fault.log",
        "upstream": "logs/seqdet.upstream.log"}


def archives():
    evidence = json.loads((ROOT / "evidence.json").read_bytes())
    require(set(evidence) == {"source.json", "run.py", "probe.sv", *LOGS.values()},
            "Evidence manifest incomplete")
    for rel, digest in evidence.items():
        require(sha((ROOT / rel).read_bytes()) == digest, "Changed evidence: " + rel)
    require(len(SOURCE["files"]) == 8, "Incomplete upstream snapshot")
    for mode, path in LOGS.items():
        verify_transcript((ROOT / path).read_text(encoding="utf-8"), mode)


def audit():
    archives()
    item, = json.loads((ROOT / "index.json").read_bytes())
    expected = dict(id="seqdet", repo=SOURCE["repo"], commit=SOURCE["commit"], license="MIT",
                    command="python labs/sequence/run.py seqdet", passed=8, log=LOGS["normal"])
    for key, value in expected.items():
        require(item[key] == value, "Index mismatch: " + key)
    require("教学测试台修订版" in item["title"] and "误报" in item["summary"],
            "Missing testbench revision notice")
    paths = set()
    for entry in item["files"]:
        path = (ROOT / entry["path"]).resolve()
        require(ROOT in path.parents and path.is_file(), "Missing file: " + entry["path"])
        paths.add(entry["path"])
    require({LOGS["fault"], LOGS["upstream"], "probe.sv", "run.py",
             "vendor/seqdet/tb/test_seq_detector.py"} <= paths, "Missing comparison material")
    print("OK SEQDET: 8 pinned files, 4 corrected cocotb + 4 sweeps (40960 bits), "
          "mutant at sample 32 / bit 5, 3 original false rejections excluded")


if __name__ == "__main__":
    audit()
