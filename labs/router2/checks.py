"""Offline acceptance checks shared by the runner and the archive audit."""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "vendor/router2"
META_DIGEST = "50960855abfd92faf40823fda2a8601856b8aa823489ea1aa00d2bb6faa3e5b0"
META = json.loads((ROOT / "source.json").read_text(encoding="utf-8"))
SEEDS = [(1, 1813, 1394), (1234, 1743, 1553), (1000, 1781, 1452),
         (1001, 1762, 1444), (1002, 1788, 1429), (1003, 1778, 1462)]
CASES = {
    "matrix": "ac54abf380d3311b30e5f777248c8d6cb0c9459bba6ffacc8372876f5ed7e482",
    "pressure": "1fd6e780b368a0b5a3f0bc6d83175e2136d84388fb2cfa125a26ff5dc7393db6",
}
BASELINE = "4eef07fb3fbb376f1d928cb7b0f5d609aebc301728b9f509ef0863f7c94e7510"
INJECTED = "1284d9d19fa8c8bf67a4258c55b6ee012422ed34ceaef6ca42d4583ba236775b"
FAILURE = "HOLD_BROKEN tick=4 out=0 expected=a001 got=b001"
SUMMARY = "PASS router2 | upstream 6 seeds | 3 independent probes"
DETECTED = "DETECTED router2 | " + FAILURE
VERSION = "Verilator 5.020 2024-01-01 rev (Debian 5.020-1)"
BUILD = "verilator -Wall --binary --timing --assert -j 4 --top-module {0} packet_router.sv {0}.sv"
PLAY = "./obj_dir/Vtimeline"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sources():
    require(sha256((ROOT / "source.json").read_bytes()).hexdigest() == META_DIGEST, "Changed source metadata")
    paths = {p.relative_to(VENDOR).as_posix() for p in VENDOR.rglob("*") if p.is_file()}
    require(paths == set(META["files"]) and len(paths) == 12, "Unexpected upstream tree")
    for name, expected in META["files"].items():
        p = VENDOR / name
        require(not p.is_symlink() and VENDOR.resolve() in p.resolve().parents, "Invalid source path")
        data = p.read_bytes()
        require(sha256(data).hexdigest() == expected, "Changed upstream file: " + name)
        yield name, data


def clean(text):
    require(not re.search(r"(?im)(?:^|\s)(?:%?(?:warning|error|fatal)\b|fail(?:ed|ure)?\b|"
                          r"aborting\.\.\.|segmentation fault|traceback\b|make(?:\[\d+\])?: \*\*\*)", text),
            "Unexpected tool diagnostic")


def upstream(seed, packets, stalls):
    return (f"PASS packet_router seed={seed} cycles=2000 accepted={packets} "
            f"delivered={packets} stalls={stalls}")


def check_upstream(text, case):
    clean(text)
    seen = [line for line in text.splitlines() if line.startswith("PASS ")]
    require(seen == [upstream(*case)] and text.count("./obj_dir/Vpacket_router\n") == 1
            and text.count('verilator -Wall --cc --exe --build -j 0') == 1
            and text.count('-CFLAGS "-std=c++17 -O2"') == 1, "Upstream regression mismatch")


def check_vectors(case, driver):
    digest = sha256(driver.finish()).hexdigest()
    require(digest == CASES[case], "Unexpected stimulus or reference response: " + case)


def check_trace(text, fault):
    rows = [line for line in text.splitlines() if line.startswith("TRACE ")]
    require(len(rows) == (5 if fault else 12), "Incomplete timeline")
    for tick, line in enumerate(rows):
        words = dict(cell.split("=") for cell in line.split()[1:])
        require(int(words["tick"]) == tick, "Nonconsecutive ticks")
        for a,b,c in (("iv", "ir", "take"), ("ov", "or", "send")):
            require(int(words[a], 2) & int(words[b], 2) == int(words[c], 2), "Handshake mismatch")
    if fault:
        require("iv=10 ir=10 dest=00" in rows[3] and "o0=a001 o1=a002 take=10 send=10" in rows[3]
                and "iv=01 ir=01" in rows[4] and "src=01 o0=b001" in rows[4]
                and text.count(FAILURE) == 1, "Expected overwrite not observed")
    else:
        clean(text)
        require("iv=10 ir=00 dest=00" in rows[3] and "src=00 o0=a001" in rows[4]
                and text.count("TIMELINE PASS ticks=12 accepted=8 delivered=8") == 1, "Missing normal hold")
    require(sha256(text.encode()).hexdigest() == (INJECTED if fault else BASELINE),
            "Unexpected simulator output in timeline")
