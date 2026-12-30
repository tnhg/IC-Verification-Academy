"""Loopback tests for the four stimulus labs. Pass --xsim for a second RTL simulator."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ("baseline", "fault_a", "fault_b", "fault_c")
SEEDS = (1, 17, 2026)
# Test specifications independent of both the case metadata and the backend models.
# Project, input order and widths, output width, first sample (ns), scenario labels.
SPECS = {
    "drive-pattern": ("seqdet", {"i_data": 1}, 1, 16, ["三个 1", "四个 1", "重叠命中", "前缀中断"]),
    "drive-ram": ("ram", {"we": 1, "wa": 3, "wd": 8, "ra": 3}, 8, 86,
                  ["禁止写入", "同址写读", "只差最高位", "写入奇数"]),
    "drive-rr": ("rr", {"req": 3, "accept": 1}, 3, 14, ["空闲", "单路成交", "多路成交", "下游停顿"]),
    "drive-pwm": ("pwm", {"reset": 1, "duty": 2}, 1, 16, ["复位", "周期起点", "边界前设定不同", "周期末拍"]),
}
# Each of these plans covers all four scenarios and detects all three mutants.
# Manually identified first differences and shortest matching subsequence.
DIRECTED = {
    "seqdet": ([[int(b)] for b in "0110111110"], [7, 9, 6], list(range(2, 10))),
    "ram": ([[0, 0, 0, 1], [1, 4, 3, 0], [0, 4, 8, 4], [1, 3, 255, 3]], [2, 3, 3], [2, 3]),
    "rr": ([[0, 0], [2, 1], [7, 0], [7, 1], [7, 1], [0, 0]], [3, 4, 3], [2, 3, 4]),
    "pwm": ([[1, 0], [0, 3], [0, 1], [0, 1], [0, 2], [0, 0], [0, 3], [0, 0]], [2, 2, 6], [2, 3, 4, 5, 6]),
}
# The quiet cases may hit scenarios but have no divergence. The minimal cases
# each detect just one mutant and cannot lose a single input cycle.
QUIET = {"seqdet": [[1], [1], [0]], "ram": [[1, 7, 254, 7]], "rr": [[0, 1]], "pwm": [[1, 3]]}
MINIMAL = {"seqdet": [[1]] * 3, "ram": [[0, 7, 255, 7]], "rr": [[7, 0], [7, 1]], "pwm": [[0, 0]]}


def evaluate(project, rows):
    """Compute pre/post-edge values from RTL rules, without using labs.stimulus.models."""
    if project == "seqdet":
        # Explicit Moore state transitions for the three different transition graphs.
        normal = lost = sticky = 0
        run = 0
        for bit, in rows:
            was_run = run
            run = run + 1 if bit else 0
            normal = (1, 2, 3, 4, 4)[normal] if bit else 0
            lost = (1, 2, 3, 4, 1)[lost] if bit else 0
            sticky = (1, 2, 3, 4, 4)[sticky] if bit else (2 if sticky == 2 else 0)
            yield (normal == 4, normal in (3, 4), lost == 4, sticky == 4), (
                run >= 3, run >= 4, run >= 5, not bit and was_run >= 2)
    elif project == "ram":
        # Recover each location from the most recent applicable write, including this edge.
        for i, (we, wa, wd, ra) in enumerate(rows):
            writes = rows[:i+1][::-1]
            value = next((d for en, a, d, _ in writes if en and a == ra), 0)
            alias = next((d for en, a, d, _ in writes if en and a & 3 == ra & 3), 0)
            unchecked = next((d for _, a, d, _ in writes if a == ra), 0)
            yield (value, alias, unchecked, value & 254), (
                not we, we and wa == ra, we and abs(wa - ra) == 4, we and wd & 1)
    elif project == "rr":
        # A queue of one-hot priorities rotates AFTER the observable grant.
        queues = [[1, 2, 4] for _ in range(4)]
        for req, accept in rows:
            winners = [next((bit for bit in q if req & bit), 0) for q in queues]
            multiple = req & (req - 1)
            yield winners, (req == 0, accept and req and not multiple, accept and multiple, req and not accept)
            if req:
                for j in (0, 2, 3):
                    if accept or j == 2:
                        q = queues[j]
                        split = 1 if j == 3 else q.index(winners[j]) + 1
                        queues[j] = q[split:] + q[:split]
    elif project == "pwm":
        # A period is a block of four non-reset inputs since the latest reset.
        reset_duty, settings = 0, []
        for reset, duty in rows:
            if reset:
                reset_duty, settings = duty, []
                yield (0,) * 4, (True, False, False, False)
                continue
            block, pos = divmod(len(settings), 4)
            active = settings[4 * block - 1] if block else reset_duty
            yield (pos < active, pos <= active, pos < duty, pos < reset_duty), (
                False, pos == 0, pos != 3 and duty != active, pos == 3)
            settings.append(duty)
    else:
        raise AssertionError(project)


def expected(project, rows):
    trace, first, bins = [], [None] * 3, [[] for _ in range(4)]
    for i, (values, hits) in enumerate(evaluate(project, rows), 1):
        trace.append(list(map(int, values)))
        for j in range(3):
            if values[0] != values[j+1] and first[j] is None:
                first[j] = i
        for j, hit in enumerate(hits):
            if hit:
                bins[j].append(i)
    return trace, first, bins


def shortest(project, rows, first):
    """Enumerate bit masks and use an exact set, not merely a count of failures."""
    target = {j for j, pos in enumerate(first, 1) if pos is not None}
    if not target:
        return None
    n = len(rows)
    candidates = [[i+1 for i in range(n) if mask & (1 << i)] for mask in range(1, (1 << n) - 1)]
    candidates.sort(key=lambda indices: (len(indices), indices))
    for attempt, indices in enumerate(candidates, 1):
        seq = [rows[i-1] for i in indices]
        seen = {j for values, _ in evaluate(project, seq) for j in (1, 2, 3) if values[j] != values[0]}
        if seen == target:
            return indices, attempt
    return list(range(1, n+1)), len(candidates)


def request(base, payload=None, status=200, origin=None):
    path = "/api/library" if payload is None else "/api/stimulus"
    data = None if payload is None else json.dumps(payload).encode("ascii")
    req = Request(base + path, data=data, headers={"Content-Type": "application/json", "Origin": origin or base})
    try:
        response = urlopen(req, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        body = json.load(response)
        assert response.status == status, (payload, response.status, body.get("error"))
        return body


def reject_invalid(base, server):
    plan = dict(id="drive-pattern", vectors=[[1]])
    invalid = [
        ({}, "请提供"), ([], "请提供"), (dict(plan, id=2), "请提供"), (dict(plan, extra=1), "请提供"),
        (dict(plan, id="missing"), "未知激励"), (dict(plan, vectors=[]), "1 到 12"),
        (dict(plan, vectors=[[0]]*13), "1 到 12"), (dict(plan, vectors=None), "1 到 12"),
        (dict(plan, vectors=[1]), "第 1 拍信号数量"), (dict(plan, vectors=[[1], [0, 0]]), "第 2 拍信号数量"),
    ]
    for name, (_, inputs, *_) in SPECS.items():
        for i, (key, width) in enumerate(inputs.items()):
            for value in (-1, 1 << width, True, 1.0, "1", None):
                row = [0] * len(inputs)
                row[i] = value
                invalid.append((dict(id=name, vectors=[[0]*len(row), row]), f"第 2 拍 {key} 应为 0 到 {(1<<width)-1}"))
    for payload, hint in invalid:
        body = request(base, payload, 400)
        assert set(body) == {"error"} and hint in body["error"], (payload, body)
    # The server rejects an oversized request on its headers. Don't race a
    # Windows connection close by sending a body the server will never read.
    conn = HTTPConnection(base.split("://")[1], timeout=5)
    try:
        conn.request("POST", "/api/stimulus", headers={"Content-Length": "4097", "Origin": base,
                     "Content-Type": "application/json", "Expect": "100-continue"})
        with conn.getresponse() as response:
            assert response.status == 400 and "数据长度" in json.load(response)["error"]
    finally:
        conn.close()
    assert request(base, plan, 403, "http://example.invalid") == {}
    with server.LOCK:
        assert "正在仿真" in request(base, plan, 409)["error"]
    print(f"PASS {len(invalid)+1} invalid inputs, origin and busy responses", flush=True)


def verify_wave(name, rows, trace, vcd):
    """Read per-signal event histories. Icarus and XSim assign different VCD identifiers."""
    project, inputs, width, start, _ = SPECS[name]
    assert re.search(r"\$timescale\s+1\s*ps\s+\$end", vcd)
    header, changes = vcd.split("$enddefinitions $end")
    symbols = {}
    widths = {}
    for bits, token, key in re.findall(r"(?m)^\$var \w+ (\d+) (\S+) (\w+) ", header):
        symbols[token] = key
        widths[key] = int(bits)
    signals = dict(inputs, clk=1, **{key: width for key in OUTPUTS})
    if project in ("seqdet", "rr"):
        signals["rst_n"] = 1
    assert all(widths.get(key) == w for key, w in signals.items()), (name, widths)
    events = {key: [] for key in signals}
    tick = -1
    for field in changes.splitlines():
        if field.startswith("#"):
            assert tick < int(field[1:])
            tick = int(field[1:])
        elif field and field[0] in "b01xXzZ":
            bits, token = field[1:].split() if field[0] == "b" else (field[0], field[1:])
            key = symbols[token]
            if key in events:
                value = int(bits, 2) if set(bits) <= {"0", "1"} else None
                events[key].append((tick, value))

    def read(ns, key):
        return next((v for time, v in reversed(events[key]) if time <= ns*1000), None)

    preamble = 8 if project == "ram" else 1
    assert events["clk"] == [(k*5000, k % 2) for k in range((preamble+len(rows))*2 + 1)], name
    if project == "ram":
        for addr in range(8):
            assert [read(10*addr+5, key) for key in inputs] == [1, addr, 0, 0]
    elif project == "pwm":
        assert [read(5, key) for key in inputs] == [1, 0]
    else:
        assert events["rst_n"] == [(0, 0), (10000, 1)]
    for i, row in enumerate(rows):
        edge = 10*(preamble+i)+5
        sample = start+10*i
        assert sample == edge + (-1 if project == "rr" else 1)
        for ns in (edge-1, edge, edge+1):
            assert [read(ns, key) for key in inputs] == row, (name, i+1, ns)
        actual = [read(sample, key) for key in OUTPUTS]
        assert actual == trace[i], (name, i+1, sample, actual, trace[i])


def verify_samples(name, rows, transcript, vcd):
    project, _, _, start, _ = SPECS[name]
    trace, first, bins = expected(project, rows)
    wanted = [f"SAMPLE {i+1} {start+10*i} " + " ".join(map(str, row)) for i, row in enumerate(trace)]
    actual = [line for line in transcript.splitlines() if line.startswith(("SAMPLE", "END_STIMULUS"))]
    assert actual == wanted + ["END_STIMULUS"], (name, actual, wanted)
    verify_wave(name, rows, trace, vcd)
    return trace, first, bins


def verify_measurement(name, rows, result):
    _, _, _, start, labels = SPECS[name]
    trace, first, bins = verify_samples(name, rows, result["transcript"], result["vcd"])
    assert result["vectors"] == rows and result["sample0"] == start
    assert result["trace"] == trace and result["first"] == first
    assert result["bins"] == [[label, hits] for label, hits in zip(labels, bins)]
    assert result["tool"].startswith("Icarus Verilog version 11.0 ")
    assert result["tb"].count('$display("SAMPLE ') == len(rows)
    assert result["tb"].rstrip().endswith("endmodule")


def verify_run(name, rows, result, rtl, commit, sha):
    project = SPECS[name][0]
    assert (result["id"], result["project"], result["commit"], result["sha"]) == (name, project, commit, sha)
    assert datetime.fromisoformat(result["simulatedAt"]).tzinfo is not None
    assert hashlib.sha256((rtl+result["tb"]).encode("utf-8")).hexdigest() == result["signature"]
    verify_measurement(name, rows, result)
    target = shortest(project, rows, result["first"])
    reduction = result["reduced"]
    if target is None:
        assert reduction is None
    else:
        indices, trials = target
        assert reduction["keep"] == indices and reduction["trials"] == trials, (name, rows, target)
        if len(indices) == len(rows):
            assert "replay" not in reduction
        else:
            replay = reduction["replay"]
            verify_measurement(name, [rows[i-1] for i in indices], replay)
            assert list(map(bool, replay["first"])) == list(map(bool, result["first"]))
    return result


def check_corrupt_evidence(backend, case, result):
    """Exercise the backend's actual evidence guards separately from the test oracle."""
    text = result["transcript"]
    sample = next(line for line in text.splitlines() if line.startswith("SAMPLE "))
    parts = sample.split()
    missing_end = text.replace("END_STIMULUS", "")
    records = [missing_end, "END_STIMULUS\n" + missing_end, text+sample+"\n", text.replace(sample, "")]
    for field, val in [(1, "2"), (2, "0"), (3, "x"), (3, "99"), (4, "99"), (5, "z"), (6, "99")]:
        changed = parts.copy()
        changed[field] = val
        records.append(text.replace(sample, " ".join(changed)))
    for record in records:
        try:
            backend.parse(case, result["vectors"], record)
        except RuntimeError:
            continue
        raise AssertionError("Invalid simulator record accepted: " + record)
    vcd = result["vcd"]
    edge = (result["sample0"] + (1 if case["project"] == "rr" else -1))*1000
    next_edge = edge+5000
    # Insert an unknown between the preceding clock event and the first sample.
    symbol = re.search(r"(?m)^\$var \w+ \d+ (\S+) baseline ", vcd)[1]
    at = result["sample0"] * 1000
    anchor = "#" + str(edge if at < edge else next_edge) + "\n"
    assert anchor in vcd
    bad_waves = [vcd.replace("1ps", "1ns"), vcd.replace("#0\n", "#0\n#0\n"),
                 vcd.replace(anchor, f"#{at}\nbx {symbol}\n"+anchor), vcd.rsplit("\n#", 1)[0]+"\n"]
    # Spoil only the first initialization edge. Restore the signal before the
    # first user stimulus so student rows and expected observations still match.
    key, correct, wrong = {"ram": ("wd", "b0 ", "b1 "), "pwm": ("reset", "1", "0")}.get(
        case["project"], ("rst_n", "0", "1"))
    token = re.search(r"(?m)^\$var \w+ \d+ (\S+) " + key + " ", vcd)[1]
    initial = f"\n{correct}{token}\n"
    assert initial in vcd.split("#5000\n")[0]
    bad_init = vcd.replace(initial, f"\n{wrong}{token}\n", 1)
    bad_waves.append(bad_init.replace("#10000\n", "#6000"+initial+"#10000\n", 1))
    if key == "rst_n":
        bad_waves.append(vcd.replace(" rst_n ", " missing_reset "))
    for broken in bad_waves:
        assert broken != vcd
        try:
            backend.check_vcd(case, dict(result, vcd=broken))
        except RuntimeError:
            continue
        raise AssertionError("Invalid VCD accepted: "+broken)
    return len(records) + len(bad_waves)


def verify_case(base, case, server, evidence):
    from labs.stimulus import hdl
    name = case["id"]
    project, inputs, width, _, _ = SPECS[name]
    assert case["project"] == project and case["output"][1] == width
    assert [(key, bits) for key, bits, _ in case["signals"]] == list(inputs.items())
    rtl, commit, sha = hdl.design(project)
    for label in ("starter", "directed"):
        archived = evidence[f"{name}-{label}"]
        vectors = case["starter"] if label == "starter" else archived["vectors"]
        verify_run(name, vectors, archived, rtl, commit, sha)
        assert all(archived["first"]) == (label == "directed")

    def submit(rows):
        result = request(base, dict(id=name, vectors=rows))
        return verify_run(name, rows, result, rtl, commit, sha)

    directed, first, indices = DIRECTED[project]
    plans = [directed, case["starter"], QUIET[project], MINIMAL[project]]
    for seed in SEEDS:
        rng = random.Random(seed)
        plans.append([[rng.randrange(1 << w) for w in inputs.values()] for _ in range(12)])
    results = [submit(rows) for rows in plans]
    full, _, quiet, minimal = results[:4]
    assert full["first"] == first and full["reduced"]["keep"] == indices
    assert all(hits for _, hits in full["bins"])
    assert quiet["reduced"] is None and sum(map(bool, minimal["first"])) == 1
    assert minimal["reduced"]["keep"] == list(range(1, len(MINIMAL[project])+1))
    # Repost from a fresh reset; the directed reduction must be irreducible.
    replay = full["reduced"]["replay"]
    again = submit(replay["vectors"])
    assert "replay" not in again["reduced"]
    for key in ("vectors", "trace", "first", "bins", "sample0", "tb", "transcript"):
        assert again[key] == replay[key], (name, key)
    rejected = check_corrupt_evidence(server.stimulus, case, full)
    replays = sum("replay" in (r["reduced"] or {}) for r in results)
    print(f"PASS {name}: {len(plans)+1} plans, {replays} shorter replays, first={first}, keep={indices}", flush=True)
    return (name, directed, rtl, full["tb"]), rejected


def run_xsim(example):
    name, rows, rtl, tb = example
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/"design.sv").write_bytes(rtl.encode("utf-8"))
        (work/"test.sv").write_bytes(tb.encode("ascii"))
        for tool, *args in (("xvlog", "-sv", "design.sv", "test.sv"),
                            ("xelab", "-timescale", "1ns/1ps", "-mt", "off", "stimulus_tb", "-s", "sim"),
                            ("xsim", "sim", "-runall")):
            exe = shutil.which(tool)
            assert exe, f"Add {tool} to PATH for --xsim"
            proc = subprocess.run([exe, *args], env=env, cwd=work, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
            log = proc.stdout.decode("utf-8", "backslashreplace").replace("\r", "")
            assert proc.returncode == 0 and not re.search(r"^(?:ERROR|CRITICAL WARNING|Fatal):", log, re.M), log
        verify_samples(name, rows, log, (work/"trace.vcd").read_text("ascii"))
        return f"PASS XSim {name}: {len(rows)} samples and VCD"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xsim", action="store_true", help="Cross-check all four directed plans in Vivado Simulator.")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    import server

    with tempfile.TemporaryDirectory() as tmp, server.make_server(0, Path(tmp)/"history") as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            cases = request(base)["stimulus"]
            assert cases == json.loads((ROOT/"labs/stimulus/cases.json").read_text("utf-8"))
            assert len(cases) == len(SPECS) and {case["id"] for case in cases} == SPECS.keys()
            evidence = json.loads((ROOT/"labs/stimulus/evidence.json").read_text("utf-8"))
            assert len(evidence) == 2*len(cases)
            reject_invalid(base, server)
            examples, rejected = zip(*(verify_case(base, case, server, evidence) for case in cases))
        finally:
            srv.shutdown()
            thread.join()
    print(f"PASS Icarus stimulus API, 12-cycle seeds={SEEDS}, {len(evidence)} archived runs, "
          f"{sum(rejected)} corrupted evidence checks", flush=True)
    if args.xsim:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for report in pool.map(run_xsim, examples):
                print(report, flush=True)


if __name__ == "__main__":
    main()
