"""BFS of reachable board positions. Replay short legal histories on real pins."""
from collections import Counter
from copy import copy
from functools import lru_cache
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from score import Board
from simulate import BUILD, PIN, ROOT, RTL, VENDOR, check_sources, clean_paths, digest, require


def advance(board, pos):
    dup = copy(board)
    dup.cells = board.cells.copy()
    result = dup.step(pos, False)
    return dup, result


def word(fields):
    x, o, turn, winner, over, illegal = fields
    bits = f"{x}{o}{turn}{int(winner):02b}{over}{illegal}"
    require(len(bits) == 23, "Wrong output width")
    return f"{int(bits, 2):06x}\n"


@lru_cache(maxsize=1)
def vectors():
    root = Board()
    states = [(root, ())]
    seen = {tuple(root.cells)}
    paths, truth, outcomes = [], [], Counter()
    # Append one canonical shortest legal history for each newly observed position.
    for board, history in states:
        outcomes[board.winner] += 1
        packed = (len(history) << 36) | sum(n << (4*i) for i, n in enumerate(history))
        paths.append(f"{packed:010x}\n")
        # Square 15 never changes the board. Here we need the no-pulse state.
        anchor = advance(board, 15)[1][:-1] + ("0",)
        truth.append(word(anchor))
        for pos in range(16):
            other, fields = advance(board, pos)
            truth.append(word(fields))
            key = tuple(other.cells)
            if fields[-1] == "0" and key not in seen:
                seen.add(key)
                states.append((other, (*history, pos)))
    require(outcomes == {0: 4520, 1: 626, 2: 316, 3: 16}, "Incorrect reachable states")
    return {"paths.hex": "".join(paths).encode("ascii"), "truth.hex": "".join(truth).encode("ascii")}


def header():
    return (f"COMMIT {PIN['commit']}\nRTL SHA256 {PIN['files'][RTL]}\n"
            + "PROBE SHA256 " + digest((ROOT/"probe.sv").read_bytes()) + "\n"
            + "".join(f"{key} SHA256 {digest(data)}\n" for key, data in vectors().items()))


def verify_probe(log):
    require(log.startswith(header()), "Probe source or vectors differ")
    require(not re.search(r"(?mi)^(?:ERROR|FATAL|FAIL|CRITICAL WARNING):|PROBE_FAIL", log), "Probe error")
    require(re.findall(r"^EXIT (\w+) (\d+)$", log, re.M) == [(s, "0") for s in ("xvlog", "xelab", "xsim")],
            "Probe did not complete")
    require(log.count("Built simulation snapshot board_scan") == log.count("$finish called at time") == 1,
            "Expected one complete probe run")
    states = 5478 * 2
    expected = [5478, 20*states, 16*states, states, states, states, states, 20*states, 62*states + 2]
    pattern = (r"^SCAN boards=(\d+) anchors=(\d+) moves=(\d+) idle=(\d+) clear=(\d+) "
               r"both=(\d+) reset=(\d+) recovery=(\d+) checks=(\d+)$")
    require(re.findall(pattern, log, re.M) == [tuple(map(str, expected))], "Incomplete reachable board scan")
    return re.search(pattern, log, re.M)[0]


def probe():
    check_sources()
    BUILD.mkdir(exist_ok=True)
    chunks = [header()]
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="probe-") as directory:
        temp = Path(directory)
        for name, data in vectors().items():
            (temp / name).write_bytes(data)
        shutil.copyfile(VENDOR / RTL, temp/"ttt_engine.sv")
        shutil.copyfile(ROOT/"probe.sv", temp/"probe.sv")
        env = os.environ.copy()
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
        for args in (["xvlog", "-sv", "ttt_engine.sv", "probe.sv"],
                     ["xelab", "-timescale", "1ns/1ps", "board_scan", "-s", "board_scan", "-mt", "4"],
                     ["xsim", "board_scan", "-R"]):
            exe = shutil.which(args[0])
            require(exe, f"Missing {args[0]}")
            proc = subprocess.run([exe, *args[1:]], cwd=temp, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
            output = clean_paths(proc.stdout.decode("utf8", "backslashreplace"), temp)
            chunks.extend(["$ " + " ".join(args) + "\n", output, f"EXIT {args[0]} {proc.returncode}\n"])
            require(proc.returncode == 0, f"Probe failed: {output[-1200:]}")
    return "".join(chunks)


if __name__ == "__main__":
    text = probe()
    (BUILD/"probe.log").write_bytes(text.encode("utf8"))
    print(verify_probe(text))
