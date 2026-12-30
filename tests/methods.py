"""Exercise the real HTTP UVM workshop. Add --live for four fresh XSim builds."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "labs/methods"
FIELDS = {
    "write-copy": ["lane", "data", "last", "stamp"],
    "write-compare": ["match"],
    "write-keep": ["lane", "data", "last", "stamp"],
    "write-reply": ["lane", "data", "last", "sequence_id", "transaction_id"],
}
# Expected failing row numbers, including known X/Z cases.
MISSES = {"write-copy": [2, 6, 7, 8], "write-compare": [2, 7, 8, 10],
          "write-keep": list(range(1, 7)), "write-reply": list(range(1, 7))}
ALT = {
    "write-copy": "this.data = src.data;\nlast = src.last;\nlane = src.lane;\nstamp = '0;",
    "write-compare": ("return !(this.lane != other.lane) && !(this.data !== other.data) "
                      "&& !(last !== other.last);"),
    "write-keep": "$cast(snap, t.clone());\nhistory.push_back(snap);",
    "write-reply": ("rsp.set_sequence_id(req.get_sequence_id());\nrsp.set_transaction_id(req.get_transaction_id());\n"
                    "rsp.last = req.last;\nrsp.data = req.data;\nrsp.lane = req.lane;"),
}
PATH = "/api/methods"
PREVIEW, ARCHIVE = PATH+"/preview", PATH+"/archive"


def beat(lane, data, last, *metadata):
    return [str(lane), f"{data:08b}" if isinstance(data, int) else data, str(last), *map(str, metadata)]


def vectors(name):
    """Independent, fixed specification. No calls to vectors.py or the judge."""
    if name == "write-copy":
        values = [(0, 0, 0, 0), (0, 0, 1, 0), (2, 0, 0, 0), (0, 240, 0, 0), (0, 0, 0, 9),
                  (3, 165, 1, 12), (1, "zzxx0011", "x", 33), (2, "01xz1010", "z", 1003)]
        for i, args in enumerate(values, 1):
            row = beat(*args)
            yield i, "src   "+" · ".join(row), [row], row
    elif name == "write-compare":
        ref = (1, 58, 0, 7)
        pairs = [
            (ref, ref), (ref, (2, 58, 0, 7)), (ref, (1, 59, 0, 7)), (ref, (1, 186, 0, 7)),
            (ref, (1, 58, 1, 7)), (ref, (1, 58, 0, 88)), ((1, "zzxx0011", "x", 33),)*2,
            ((1, "xxxx0000", 1, 1), (1, "xxxx0000", 1, 2)),
            ((1, "zzzz0000", 1, 1), (1, "xxxx0000", 1, 1)), ((0, 255, "z", 1),)*2,
            ((0, 255, "x", 1), (0, 255, "z", 1)), ((2, "01xz1010", "z", 1003), (0, 0, 0, 0))]
        for i, (lhs, rhs) in enumerate(pairs, 1):
            a, b = beat(*lhs), beat(*rhs)
            note = "\n当前   "+" · ".join(a)+"\n对方   "+" · ".join(b)
            yield i, note, [a, b], [str(int(a[:3] == b[:3]))]
    elif name == "write-keep":
        for i, data in enumerate([17, 34, 51, 68, 85, 161], 1):
            row = beat([0, 1, 2, 0, 1, 0][i-1], data, int(i >= 5), i)
            # All history elements are inspected AFTER the final source overwrite.
            yield 7, f"第 {i} 次广播   "+" · ".join(row), [row], row
    elif name == "write-reply":
        # In observed order, with the original request numbers retained for display.
        ordered = [(2, 1, 18, 1, 3, 22), (4, 2, 34, 1, 7, 22), (3, 1, 33, 0, 7, 11),
                   (1, 0, 17, 0, 3, 11), (6, 1, "11xz0011", "x", 17, 99), (5, 3, 170, 1, 17, 98)]
        for i, (index, *args) in enumerate(ordered, 1):
            row = beat(*args)
            yield i, f"按第 {index} 号请求构造   "+" · ".join(row), [row], row


def observed(name, mode, inputs, wanted):
    actual = wanted.copy()
    if mode == "alternate" and name == "write-copy":
        actual[3] = "0"
    if mode != "starter":
        return actual
    if name == "write-copy":
        actual[2] = "0"
    elif name == "write-compare":
        # == followed by conversion to bit yields 1 only for known equal data and last.
        # The starting implementation never inspects the lane.
        a, b = ("".join(row[1:3]) for row in inputs)
        actual[0] = str(int(a == b and set(a) <= {"0", "1"}))
    elif name == "write-keep":
        actual = beat(3, 238, 0, 999)
    elif name == "write-reply":
        actual[3] = "-1"
    return actual


def request(base, path, payload=None, status=200):
    data = payload if isinstance(payload, bytes) else None if payload is None else json.dumps(payload).encode("ascii")
    req = Request(base+path, data=data, headers={"Origin": base, "Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=480)
    except HTTPError as exc:
        response = exc
    with response:
        body = json.load(response)
        assert response.status == status, (path, payload, response.status, body.get("error"))
        return body


def validate_preview(base, case, code):
    name = case["id"]
    preview = request(base, PREVIEW, dict(id=name, code=code))
    assert set(preview) == {"id", "source", "sha"} and preview["id"] == name
    source = preview["source"]
    assert sha256(source.encode("ascii")).hexdigest() == preview["sha"]
    assert "module classroom;" in source and source.rstrip().endswith("endmodule")
    assert source.count("// BEGIN STUDENT") == source.count("// END STUDENT") == 1
    pre, rest = source.split("// BEGIN STUDENT")
    submitted = rest.split("// END STUDENT")[0]
    assert case["slot"]+"(" in pre[pre.rindex("function "):], case["context"]
    assert re.sub(r"\s+|this\.", "", code) == re.sub(r"\s+", "", submitted)
    assert source.count("      #1;") == (7 if name == "write-keep" else case["total"])
    # Reconstruct the actual SV inputs from the executable statements, independent of the JSON rows.
    literals = re.findall(r"([ab])\.load_values\(2'd(\d), 8'b([01xz]{8}), 1'b([01xz]), (\d+)\);", source)
    expected = []
    seq, txn = [], []
    for n, (_, _, inputs, _) in enumerate(vectors(name), 1):
        for obj, values in zip(("a", "b"), inputs):
            if name == "write-reply":
                seq.append(values[3])
                txn.append(values[4])
                values = values[:3] + [str(n)]
            expected.append((obj, *values))
    assert literals == expected, (name, literals, expected)
    if name == "write-reply":
        assert re.findall(r"a\.set_sequence_id\((\d+)\);", source) == seq
        assert re.findall(r"a\.set_transaction_id\((\d+)\);", source) == txn
    elif name == "write-copy":
        assert source.count("a.load_values(3, 8'hcc, 0, 900);") == len(expected)
    elif name == "write-keep":
        assert source.count("ap.write(a);") == len(expected)
        assert source.rindex("ap.write(a);") < source.index("a.load_values(3, 8'hee, 0, 999);")
    return preview


def validate_result(case, mode, preview, result):
    name = case["id"]
    assert all(result[k] == v for k, v in preview.items())
    assert result["tool"] == "XSim 2023.2 · UVM 1.2"
    assert case["fields"] == result["fields"] == FIELDS[name]
    log, rows = result["log"], result["rows"]
    assert len(rows) == result["total"] == case["total"] == len(list(vectors(name)))
    bad, observations = [], []
    for i, (ns, note, inputs, want) in enumerate(vectors(name), 1):
        got = observed(name, mode, inputs, want)
        if got != want:
            bad.append(i)
        row = rows[i-1]
        assert row["n"] == i and row["ns"] == ns and row["input"].endswith(note), row
        assert row["expected"] == want and row["actual"] == got and row["ok"] is (got == want), row
        observations.append(f"OBS {i} {ns} "+" ".join(got))
    target = MISSES[name] if mode == "starter" else [5, 6, 7, 8] if mode == "alternate" and name == "write-copy" else []
    assert bad == target, (name, mode, bad)
    assert result["first"] == (bad[0] if bad else None)
    assert result["passed"] == len(rows)-len(bad) and result["ns"] == ns
    assert log.splitlines()[0] == f"LAB {name} SHA256 {preview['sha']}"
    assert re.findall(r"^OBS .*$", log, re.M) == observations
    marker = f"SUMMARY {name} checks={len(rows)} mismatches={len(bad)} ns={ns}"
    assert re.findall(r"^SUMMARY .*$", log, re.M) == [marker]
    marks = ["Built simulation snapshot sim", "# xsim {sim}", "UVM-1.2", "[RNTST] Running test lab_test...",
             observations[0], observations[-1], marker, "[TEST_DONE] 'run'", "--- UVM Report Summary ---",
             f"$finish called at time : {ns} ns", "Exiting xsim at"]
    indices = [log.index(m) for m in marks]
    assert all(log.count(m) == 1 for m in marks) and indices == sorted(indices)
    assert re.findall(r"^# xsim .*?-sv_seed (\d+)", log, re.M) == ["1"]
    assert re.findall(r"^\[CONTENT\]\s+(\d+)$", log, re.M) == (["1"] if bad else [])
    for level in ("ERROR", "FATAL", "WARNING"):
        count = int(level == "ERROR" and bool(bad))
        assert re.findall(rf"^UVM_{level} *: *(\d+)$", log, re.M) == [str(count)]
        lines = re.findall(rf"^UVM_{level} (?! *:).*$", log, re.M)
        assert len(lines) == count
        if count:
            assert lines[0].endswith(f"@ {ns*1000}: uvm_test_top [CONTENT] Observed values differ from the contract")
            assert log.index(marker) < log.index(lines[0]) < log.index("[TEST_DONE] 'run'")
    if mode == "alternate":
        assert datetime.fromisoformat(result["simulatedAt"]).tzinfo is not None and "mode" not in result
    else:
        assert result["mode"] == mode and "simulatedAt" not in result
        assert log == (LAB/"logs"/f"{name}.{mode}.log").read_text("utf-8")
    print(f"PASS {name} {mode}: {result['passed']}/{len(rows)}, wrong={bad}, ns={ns}", flush=True)


def live(base, cases, server, workspace):
    for case in cases:
        name = case["id"]
        code = ALT[name]
        preview = validate_preview(base, case, code)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(request, base, PATH, dict(id=name, code=code))
            until = time.monotonic()+10
            while not server.LOCK.locked() and not pending.done() and time.monotonic() < until:
                time.sleep(0.02)
            assert server.LOCK.locked(), (name, pending)
            assert "正在仿真" in request(base, PATH, dict(id=name, code=code), 409)["error"]
            assert request(base, PREVIEW, dict(id=name, code=code)) == preview
            assert request(base, ARCHIVE, dict(id=name, mode="solution"))["first"] is None
            result = pending.result()
        validate_result(case, "alternate", preview, result)
        assert (workspace/".runs"/(name+".log")).read_text("utf-8") == result["log"]
        assert not list((workspace/".runs").glob("compile-*"))


def invalid_requests(base, server, cases):
    """Both code endpoints reject malformed bodies before launching XSim."""
    good = dict(id="write-copy", code="lane = src.lane;")
    invalid = [
        ({}, "题号"), ([], "题号"), ({"id": "write-copy"}, "题号"),
        (dict(good, id=False), "题号"), (dict(good, id="unknown"), "题号"), (dict(good, extra=1), "题号"),
        (b"{", "Expecting"), (b"null", "题号"),
    ]
    invalid += [(dict(good, code=v), "640") for v in (None, 0, [], {}, "", "  ", good["code"].ljust(641))]
    snippets = {
        "write-copy": [
            ("// just a comment", "有效语句"), ("lane = src.data;", "应为 lane"), ("data = src.data", "末尾"),
            ("lane = src.lane;\r\n  #1;", "第 2 行第 3 列"), ("lane <= src.lane;", "未开放"),
            ("lane = '0;"*11, "10 条"), (";"*145, "144"), ("data=other.data;", "应为 src"),
        ],
        "write-compare": [
            ("return data === other.lane;", "应为 data"), ("return data = other.data;", "应为"),
            ("return !(lane == other.lane;", "应为 )"), ("return !lane != other.lane;", "应为 ("),
            ("return "+"("*13+"lane==other.lane"+")"*13+";", "12 层"),
            ("return last===other.last; return last===other.last;", "多余"),
            ("return data === other.data & last === other.last;", "未开放"),
        ],
        "write-keep": [
            ("history.push_back(snap);", "入队前"), ("snap = t; snap.data = '0; history.push_back(snap);", "广播"),
            ("snap.copy(t); history.push_back(snap);", "广播"),
            ("snap = new();", "入队"), ("history.push_back(t);history.push_back(t);", "多余"),
            ("snap = new();"*10+"history.push_back(snap);", "10 条"),
            ("$cast(snap,t.copy());history.push_back(snap);", "应为 clone"),
        ],
        "write-reply": [
            ("rsp.set_id_info(rsp);", "应为 req"), ("rsp.set_transaction_id(1);", "未开放"),
            ("rsp.set_sequence_id(req);", "应为 ."), ("req.lane = req.lane;", "应为 rsp"),
            ("rsp.stamp = req.stamp;", "应为"), ("rsp.data = req.lane;", "应为 data"),
        ],
    }
    for name, examples in snippets.items():
        invalid += [(dict(id=name, code=code), hint) for code, hint in examples]
    for path in (PREVIEW, PATH):
        for payload, hint in invalid:
            body = request(base, path, payload, 400)
            assert set(body) == {"error"} and hint in body["error"], (path, payload, body)
    archives = [{}, [], {"id": "write-copy", "mode": True}, {"id": "write-copy", "mode": "live"},
                {"id": "write-copy", "mode": "starter", "extra": 1}, {"id": "other", "mode": "solution"}]
    for data in archives:
        assert "归档" in request(base, ARCHIVE, data, 400)["error"]
    for path in (PATH, PREVIEW, ARCHIVE):
        for origin, length, status in [(base, 0, 400), (base, 4097, 400), ("http://example.invalid", 2, 403)]:
            connection = HTTPConnection(base.split("://")[1], timeout=5)
            try:
                connection.request("POST", path, headers={"Content-Length": str(length), "Origin": origin,
                                   "Content-Type": "application/json", "Expect": "100-continue"})
                with connection.getresponse() as response:
                    assert response.status == status
                    if status == 400:
                        assert "数据长度" in json.load(response)["error"]
            finally:
                connection.close()
    baseline = request(base, PREVIEW, good)
    for code in (good["code"].ljust(640), "// 说明\r\nthis.lane=src.lane; // 保留通道号"):
        assert request(base, PREVIEW, dict(good, code=code)) == baseline
    for code in ("lane='1;"*10, "lane='0;"):
        request(base, PREVIEW, dict(good, code=code))
    with server.LOCK:
        assert "正在仿真" in request(base, PATH, good, 409)["error"]
        assert request(base, PREVIEW, good) == baseline
        assert request(base, ARCHIVE, dict(id=cases[0]["id"], mode="starter"))["first"] == 2
    print(f"PASS {2*len(invalid)+len(archives)+9} invalid requests, limits, CRLF, independent reads while busy", flush=True)


def damaged_evidence(base, workspace, methods, cases):
    """Verify archived byte integrity via HTTP, then isolate the semantic log checks."""
    manifest = json.loads((workspace/"evidence.json").read_text("utf-8"))
    assert len(manifest) == 2*len(cases)
    rejected = 0
    for case in cases:
        name = case["id"]
        for mode in ("starter", "solution"):
            payload = dict(id=name, mode=mode)
            file = workspace / "logs" / f"{name}.{mode}.log"
            raw = file.read_bytes()
            assert sha256(raw).hexdigest() == manifest[file.name]
            try:
                file.write_bytes(raw+b"\n")
                body = request(base, ARCHIVE, payload, 500)
                assert set(body) == {"error"} and "档案摘要" in body["error"], body
            finally:
                file.write_bytes(raw)
            source, checks = methods.solve(dict(id=name, code=case[mode]))
            log = raw.decode("utf-8")
            methods.verify(name, source, checks, log)
            first = next(line for line in log.splitlines() if line.startswith("OBS "))
            broken = [
                log.replace("SHA256 ", "SHA25 ", 1),
                log.replace("$ xvlog ", "$ missing ", 1),
                log.replace("Built simulation snapshot sim", "", 1),
                log.replace("UVM-1.2", "UVM-0.0", 1),
                log.replace("-autoloadwcfg -runall -sv_seed 1", "-autoloadwcfg -runall -sv_seed 2", 1),
                log.replace(first, ""), log.replace(first, first+"\n"+first), log.replace(first, first+" 0"),
                log.replace(first, "OBS 0 0 "+" ".join(first.split()[3:])),
                log.replace(first, " ".join(first.split()[:-1])+" invalid"),
                log.replace("mismatches=", "mismatches=9", 1),
                re.sub(r"(?m)^UVM_INFO .*?\[TEST_DONE\].*\n", "", log),
                log.replace("[RNTST]     1", "[RNTST]     2"),
                log.replace("$finish called at time :", "$finish called at time : 99", 1),
                log.replace("Exiting xsim at", "", 1),
                log + "WARNING: unexpected classroom warning\n",
                log + "UVM_ERROR @ 0: reporter [EXTRA] unexpected\n",
            ]
            if mode == "starter":
                broken.extend([log.replace("UVM_ERROR ", "UVM_FATAL ", 1),
                               log.replace("[CONTENT]     1", "[OOPS]     1"),
                               log.replace("Observed values differ from the contract", "different message")])
                # Start with a known failing row. Changing it cannot affect the summary,
                # so a rejection must be due to the numerical representation itself.
                damaged = next(s for s in log.splitlines() if s.startswith(f"OBS {MISSES[name][0]} "))
                for i, field in enumerate(FIELDS[name], 3):
                    if field not in ("sequence_id", "transaction_id", "stamp"):
                        continue
                    lo, hi = (0, 2**32-1) if field == "stamp" else (-2**31, 2**31-1)
                    for val in (lo, hi, lo-1, hi+1, "-0", "01"):
                        parts = damaged.split()
                        parts[i] = str(val)
                        patched = log.replace(damaged, " ".join(parts), 1)
                        if val in (lo, hi):
                            methods.verify(name, source, checks, patched)
                        else:
                            broken.append(patched)
            for item in broken:
                assert item != log
                try:
                    methods.verify(name, source, checks, item)
                except RuntimeError as error:
                    assert "未计分" in str(error)
                    rejected += 1
                else:
                    raise AssertionError((name, mode, "malformed transcript was accepted", item))
    print(f"PASS {len(manifest)} damaged HTTP archives and {rejected} rejected transcript mutations", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Compile and simulate four additional implementations")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    import server

    with tempfile.TemporaryDirectory() as tmp, server.make_server(0, Path(tmp)/"history") as srv:
        workspace = Path(tmp)/"methods"
        shutil.copytree(LAB/"logs", workspace/"logs")
        shutil.copyfile(LAB/"evidence.json", workspace/"evidence.json")
        old = server.methods.HERE
        server.methods.HERE = workspace  # Never edit archives or local student simulation output.
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            cases = request(base, "/api/library")["methods"]
            source = json.loads((LAB/"cases.json").read_text("utf-8"))
            assert len(cases) == len(source) == len(FIELDS)
            assert [case["id"] for case in cases] == list(FIELDS)
            for case, raw in zip(cases, source):
                assert all(case[k] == v for k, v in raw.items())
                for mode in ("starter", "solution"):
                    preview = validate_preview(base, case, case[mode])
                    assert (preview["sha"] == case["version"]) == (mode == "solution")
                    result = request(base, ARCHIVE, dict(id=case["id"], mode=mode))
                    validate_result(case, mode, preview, result)
                validate_preview(base, case, ALT[case["id"]])
            invalid_requests(base, server, cases)
            damaged_evidence(base, workspace, server.methods, cases)
            assert not (workspace/".runs").exists()
            if args.live:
                live(base, cases, server, workspace)
        finally:
            srv.shutdown()
            thread.join()
            server.methods.HERE = old


if __name__ == "__main__":
    main()
