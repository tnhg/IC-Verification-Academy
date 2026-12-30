"""Real loopback judge tests. Add --xsim to replay downloads on a second simulator."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
# Input count, legal output count, starter failures, first failing vector (one-based).
COUNTS = {
    "fire": (8, 1, 1, 4),
    "write-hit": (128, 8, 8, 1),
    "strict": (64, 4, 32, 3),
    "response": (32, 2, 2, 17),
    "one-grant": (64, 13, 14, 9),
    "div-check": (61440, 240, 1680, 385),
}
ALTERNATIVES = {
    "fire": "!(!rst_n || !valid || !ready)",
    "write-hit": "we && !(wa ^ ra)",
    "strict": "!(observed !== expected)",
    "response": "resp === (err * 2'b10)",
    "one-grant": ("(!req && !grant) || (((grant == 1) || (grant == 2) || (grant == 4)) "
                  "&& ((grant & req) != 0))"),
    "div-check": "(r <= n) && (d > r) && ((n + 8'd0 - r) == (q * d))",
}


def bit(value):
    return "1" if value else "0"


def truth(name):
    """Independent expected inputs, pass condition and starter output, including X and Z."""
    if name == "fire":
        for n in range(8):
            rst_n, valid, ready = f"{n:03b}"
            yield dict(rst_n=rst_n, valid=valid, ready=ready), bit(n == 7), bit(n % 4 == 3)
    elif name == "write-hit":
        for n in range(128):
            we, wa, ra = n >> 6, (n >> 3) & 7, n & 7
            row = dict(we=str(we), wa=f"{wa:03b}", ra=f"{ra:03b}")
            yield row, bit(we and (wa ^ ra) == 0), bit(wa == ra)
    elif name == "strict":
        for expected, msb, lsb in product(("00", "01", "10", "11"), "01xz", "01xz"):
            actual = msb + lsb
            # A definite unequal bit forces == to 0 even if the other bit is X/Z.
            unequal = any(a in "01" and a != b for a, b in zip(actual, expected))
            got = "0" if unequal else "1" if actual == expected else "x"
            yield dict(observed=actual, expected=expected), bit(actual == expected), got
    elif name == "response":
        for err, msb, lsb in product("01", "01xz", "01xz"):
            resp = msb + lsb
            yield dict(err=err, resp=resp), bit((err, resp) in (("0", "00"), ("1", "10"))), bit(resp == "00")
    elif name == "one-grant":
        for req, grant in product(range(8), repeat=2):
            allowed = not (grant & ~req)
            valid = allowed and bin(grant).count("1") == int(req != 0)
            yield dict(req=f"{req:03b}", grant=f"{grant:03b}"), bit(valid), bit(allowed)
    elif name == "div-check":
        # The downloaded bench uses integer / and %. Reconstruct with a wide multiply instead.
        for n, d, q, r in product(range(16), range(1, 16), range(16), range(16)):
            row = dict(n=f"{n:04b}", d=f"{d:04b}", q=f"{q:04b}", r=f"{r:04b}")
            wide = q*d + r
            yield row, bit(r < d and n == wide), bit(r < d and n == wide % 16)
    else:
        raise AssertionError(name)


def expectations(case):
    name = case["id"]
    results = {key: [0, []] for key in ("starter", "solution", "alternate", "0", "1")}
    positives = 0
    for index, (row, want, starter) in enumerate(truth(name), 1):
        positives += int(want)
        for key, got in (("starter", starter), ("0", "0"), ("1", "1")):
            if got != want:
                results[key][0] += 1
                misses = results[key][1]
                if len(misses) < 4:
                    misses.append(dict(index=index, **row, want=want, got=got))
    errors, misses = results["starter"]
    assert (index, positives, errors, misses[0]["index"]) == COUNTS[name], name
    assert (case["total"], case["positives"]) == (index, positives), name
    return results


def request(base, payload=None, status=200):
    path = "/api/library" if payload is None else "/api/judge"
    data = None if payload is None else json.dumps(payload).encode("ascii")
    req = Request(base + path, data=data, headers={"Content-Type": "application/json", "Origin": base})
    try:
        response = urlopen(req, timeout=45)
    except HTTPError as error:
        response = error
    with response:
        body = json.load(response)
        assert response.status == status, (payload, response.status, body.get("error"))
        return body


def check_rejections(base):
    invalid = [
        ("", "请填写"), ("   ", "缺少一个值"), ("valid &&", "缺少一个值"),
        ("valid ready", "缺少运算符"), ("(valid && ready", "左括号"),
        ("ready)", "右括号"), ("ready = valid", "赋值符"),
        ("rst && valid", "没有信号 rst"), ("valid;", "不在本题语法内"),
        ("1'b2", "进制"), ("3'd8", "超过指定位宽"), ("0'h0", "1 到 32 位"),
        ("33'h1", "1 到 32 位"), ("2147483648", "2147483647"),
        ("(" * 13 + "ready" + ")" * 13, "12 层"), ("!" * 96 + "ready", "太长"),
        (" " * 241, "240"), (None, "请填写"),
    ]
    for expr, hint in invalid:
        result = request(base, dict(id="fire", expr=expr), 400)
        assert set(result) == {"error"} and hint in result["error"], (expr, result)
    for bad in ({}, {"id": "fire"}, {"id": "missing", "expr": "0"},
                {"id": "fire", "expr": "0", "extra": 1}):
        body = request(base, bad, 400)
        assert set(body) == {"error"} and "请" in body["error"], body
    print(f"PASS {len(invalid)+4} invalid expressions/requests rejected with guidance", flush=True)


def verify_case(base, case):
    name = case["id"]
    rows = expectations(case)
    scripts = []
    for key, expr in (("starter", case["starter"]), ("solution", case["solution"]),
                      ("alternate", ALTERNATIVES[name]), ("0", "0"), ("1", "1")):
        result = request(base, dict(id=name, expr=expr))
        errors, misses = rows[key]
        total, positives = COUNTS[name][:2]
        assert result["tool"].startswith("Icarus Verilog version 11.0 "), result["tool"]
        assert (result["total"], result["errors"], result["positives"]) == (total, errors, positives), (name, key)
        assert result["misses"] == misses, (name, key, result["misses"], misses)
        expected = [f"MISS {m['index']} " + " ".join(f"{k}={v}" for k, v in m.items() if k != "index")
                    for m in misses]
        expected.append(f"CHECK total={total} errors={errors} positives={positives}")
        assert result["output"].splitlines()[:len(expected)] == expected, (name, key)
        assert ("FATAL: workshop.sv:" in result["output"]) == bool(errors), (name, key)
        source = result["source"]
        assert "module workshop;" in source and source.rstrip().endswith("endmodule")
        assignment = re.findall(r"^\s*got = \((.*)\);$", source, re.M)
        assert len(assignment) == 1 and assignment[0].replace(" ", "") == expr.replace(" ", ""), (name, key)
        scripts.append((name, key, source, expected))
    first = rows["starter"][1][0]
    print(f"PASS {name} {COUNTS[name]} first={first}", flush=True)
    return scripts


def replay_icarus(scripts):
    """Compile unmodified response.source files without importing the judge or server."""
    packaged = ROOT / "labs/bonus/.runtime/usr"
    lib = packaged / "lib/x86_64-linux-gnu/ivl"
    compiler, runtime = ["/usr/bin/iverilog"], ["/usr/bin/vvp"]
    if (packaged / "bin/iverilog").is_file():
        compiler = [str(packaged/"bin/iverilog"), "-B", str(lib)]
        runtime = [str(packaged/"bin/vvp"), "-M", str(lib)]
    with tempfile.TemporaryDirectory() as tmp:
        for name, key, source, expected in scripts:
            (Path(tmp) / "workshop.sv").write_bytes(source.encode("ascii"))
            subprocess.run(compiler+["-g2012", "-s", "workshop", "-o", "sim", "workshop.sv"],
                           cwd=tmp, check=True, timeout=15)
            run = subprocess.run(runtime + ["sim"], cwd=tmp, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=15, text=True)
            assert run.returncode == int(expected[0].startswith("MISS ")), (name, key, run.stdout)
            assert run.stdout.splitlines()[:len(expected)] == expected, (name, key, run.stdout)
            if key == "starter":
                check_vectors(name, source, compiler, runtime, tmp)


def check_vectors(name, source, compiler, runtime, tmp):
    """After the verbatim replay, trace a separate temporary copy to audit every vector."""
    names = list(next(truth(name))[0]) + ["want", "got"]
    display = '      $display("VECTOR ' + " ".join(["%b"] * len(names)) + '", ' + ", ".join(names) + ');'
    anchor = "      total = total + 1;"
    assert source.count(anchor) == 1, name
    traced = source.replace(anchor, display + "\n" + anchor)
    (Path(tmp) / "traced.sv").write_bytes(traced.encode("ascii"))
    subprocess.run(compiler + ["-g2012", "-s", "workshop", "-o", "traced", "traced.sv"],
                   cwd=tmp, check=True, timeout=15)
    run = subprocess.run(runtime + ["traced"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, cwd=tmp, timeout=15)
    assert run.returncode == 1 and "Condition failed" in run.stdout, name
    rows = [line[7:] for line in run.stdout.splitlines() if line.startswith("VECTOR ")]
    assert len(rows) == COUNTS[name][0], name
    for i, (actual, (inputs, want, got)) in enumerate(zip(rows, truth(name)), 1):
        expected = " ".join([*inputs.values(), want, got])
        assert actual == expected, (name, i, actual, expected)


def replay_xsim(script):
    name, key, source, expected = script
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "workshop.sv").write_bytes(source.encode("ascii"))
        for tool, *args in (("xvlog", "-sv", "workshop.sv"),
                            ("xelab", "-timescale", "1ns/1ps", "-mt", "off", "workshop", "-s", "sim"),
                            ("xsim", "sim", "-runall")):
            binary = shutil.which(tool)
            assert binary, f"Add {tool} to PATH for --xsim"
            run = subprocess.run([binary, *args], env=env, cwd=tmp, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=90)
            output = run.stdout.decode("utf-8", "backslashreplace").replace("\r", "")
            assert run.returncode == 0 and not re.search(r"^(?:ERROR|CRITICAL WARNING):", output, re.M), output
        observed = re.findall(r"^(?:MISS|CHECK) .*$", output, re.M)
        assert observed == expected, (name, key, observed, expected)
        assert ("Fatal: Condition failed" in output) == (key == "starter"), (name, key, output)
    return f"PASS XSim download {name} {key}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xsim", action="store_true", help="Also replay starter and solution in XSim")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    import server

    scripts = []
    with tempfile.TemporaryDirectory() as tmp:
        with server.make_server(0, Path(tmp)/"history") as srv:
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{srv.server_port}"
            try:
                cases = request(base)["workshop"]
                assert cases == json.loads((ROOT/"labs/workshop/cases.json").read_text(encoding="utf-8"))
                assert len(cases) == len(COUNTS) and {c["id"] for c in cases} == COUNTS.keys()
                check_rejections(base)
                for case in cases:
                    scripts.extend(verify_case(base, case))
            finally:
                srv.shutdown()
                thread.join()
    if os.name == "nt":
        # Run the standalone files inside the same supported Ubuntu distribution.
        subprocess.run(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3", "-B", "tests/workshop.py", "--download-replay"],
                       cwd=ROOT, input=json.dumps(scripts).encode("ascii"), check=True, timeout=100)
    else:
        replay_icarus(scripts)
    total = sum(c[0] for c in COUNTS.values())
    print(f"PASS Icarus standalone downloads {len(scripts)}, audited {total} truth vectors", flush=True)
    if args.xsim:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for line in pool.map(replay_xsim, [s for s in scripts if s[1] in ("starter", "solution")]):
                print(line, flush=True)


if __name__ == "__main__":
    if os.name != "nt" and sys.argv[1:] == ["--download-replay"]:
        replay_icarus(json.load(sys.stdin))
    else:
        main()
