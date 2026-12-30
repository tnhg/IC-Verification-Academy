"""Offline checks for the four normal/fault pairs. Python 3.10+, standard library."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("cfg-route", "cfg-type", "cfg-handle", "cfg-refresh")
FILES = ("fixture.sv", *(case + ".sv" for case in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "cfg_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "cfg_lab", "-R", "-f", "test.args", "-sv_seed", "1")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    return {filename: (ROOT / "src" / filename).read_bytes() for filename in FILES}


def header():
    return "".join(f"SOURCE src/{key} SHA256 {sha(data)}\n" for key, data in sources().items())


def test_name(key):
    return key.replace("-", "_") + "_test"


def plusargs(key, fault):
    return "-testplusarg UVM_TESTNAME=" + test_name(key) + "\n" + ("-testplusarg FAULT\n" if fault else "")


def expected(key, fault):
    """Independent plan: recorded pin events follow the next positive edge."""
    rows = [f"CFG_BEGIN ns=0 fault={int(fault)}"]
    hits, last = [0, 0], [0, 0]
    drv = "uvm_test_top.drv0"

    def put(target, value, now=0, field="vif", kind="lane"):
        rows.append(f"CFG_SET ns={now} who=uvm_test_top target={target} key={field} kind={kind} value={value}")

    def get(driver, valid, lane, now=0, field="vif", kind="lane"):
        rows.append(f"CFG_GET ns={now} who=uvm_test_top.drv{driver} key={field} kind={kind} "
                    f"ok={int(valid)} cached={lane}")

    def send(driver, now, lane, data):
        tick = next(t for t in range(5, 100, 10) if t > now)
        last[lane] = data
        hits[lane] += 1
        rows.append(f"CFG_DRIVE ns={now} who=uvm_test_top.drv{driver} lane={lane} data={data:02x}")
        rows.append(f"CFG_PIN ns={tick} lane={lane} data={data:02x} hits={hits[lane]}")

    if key == "cfg-route":
        bindings = [("drv0", 0), ("*" if fault else "drv1", 1)]
        for target, lane in bindings:
            put(target, lane)
        lanes = []
        for driver in range(2):
            matches = [lane for target, lane in bindings if target in ("*", f"drv{driver}")]
            lanes.append(matches[-1])
            get(driver, True, lanes[-1])
        for driver, value in enumerate([0xa5, 0x3c]):
            send(driver, 1+10*driver, lanes[driver], value)
    elif key == "cfg-type":
        rows.append(f"CFG_CACHE ns=0 who={drv} cached=0")
        kind = "int" if fault else "lane"
        put("drv0", 1, kind=kind)
        valid = kind == "lane"
        rows.append(f"CFG_EXISTS ns=0 who={drv} key=vif lane={int(valid)} int={int(not valid)}")
        get(0, valid, 1 if valid else 0)
        if valid:
            send(0, 1, 1, 0x3c)
        else:
            rows.append(f"CFG_BLOCK ns=1 who={drv} reason=GET_MISS")
    elif key == "cfg-handle":
        put("drv0", 0)
        initial = {"token": 0x31}
        saved, cached = initial["token"], initial
        put("drv0", f"{saved:02x}", field="profile", kind="object")
        get(0, True, 0)
        get(0, True, f"{saved:02x}", field="profile", kind="object")
        if fault:
            current = {"token": 0x72}
            put("drv0", "72", 1, "profile", "object")
        else:
            current = initial
            current["token"] = 0x72
            rows.append("CFG_EDIT ns=1 who=uvm_test_top key=profile kind=object value=72")
        rows.append(f"CFG_VIEW ns=1 saved={saved:02x} cached={cached['token']:02x} "
                    f"fresh={current['token']:02x} same={int(current is cached)}")
        send(0, 1, 0, cached["token"])
    elif key == "cfg-refresh":
        put("drv0", 0)
        lane = 0
        get(0, True, lane)
        send(0, 1, lane, 0xa5)
        rows.append(f"CFG_WAIT ns=10 who={drv} stage=armed cached=0")
        put("drv0", 1, 12)
        rows.append(f"CFG_WAIT ns=12 who={drv} stage=wake cached=0")
        if not fault:
            lane = 1
            get(0, True, lane, 12)
        send(0, 13, lane, 0x3c)
    else:
        raise ValueError(f"Unknown case: {key}")
    rows.append(f"RESULT hits0={hits[0]} hits1={hits[1]} last0={last[0]:02x} last1={last[1]:02x}")
    return rows


def load_cases():
    rows = json.loads((ROOT/"cases.json").read_bytes())
    require([x["id"] for x in rows] == list(IDS), "Exercise order/identity")
    for item in rows:
        key = item["id"]
        require(item["lesson"] == key.replace("cfg-", "uvm-config-"), f"{key}: wrong lesson")
        require(item["file"] == f"src/{key}.sv" and item["log"] == f"logs/{key}.log"
                and item["faultLog"] == f"logs/{key}-fault.log", f"{key}: paths")
        require(item["why"] and item["question"] and item["title"] and
                len(item["options"]) == len(set(item["options"])) == 3 and
                item["answer"] in range(3), f"{key}: bad quiz")
        require(item["result"] == expected(key, False)[-1], f"{key}: result")
        require(item["faultResult"] == expected(key, True)[-1], f"{key}: fault result")
    return rows


def check(key, fault, log):
    label = key + (" fault" if fault else " normal")
    require(log.startswith(header() + "$ xvlog "), f"{label}: wrong source snapshot")
    require(re.findall(r"^\$ (.+)$", log, re.M) == [" ".join(cmd) for cmd in (*BUILD_CMDS, SIM)],
            f"{label}: commands")
    require(re.findall(r"^EXIT.*$", log, re.M) == ["EXIT 0"]*3 and log.endswith("EXIT 0\n"),
            f"{label}: exit status")
    require(not re.search(r"(?mi)^(?:ERROR|FATAL|CRITICAL WARNING):|WATCHDOG|UNKNOWN_DATA", log),
            f"{label}: simulator diagnostic")
    for warning in re.findall(r"^WARNING:.*$", log, re.M):
        require("[XSIM 43-4468]" in warning and "xlnx_uvm_package.sv" in warning
                and "RANDC variable" in warning, f"{label}: {warning}")
    end_ns = 20 if key in ("cfg-route", "cfg-refresh") else 10
    args = plusargs(key, fault)
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot cfg_lab",
               "EXIT 0\ntest.args\n" + args + "$ xsim ", "****** xsim v",
               "# xsim {cfg_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", f"Running test {test_name(key)}...", "\nCFG_BEGIN ", "\nRESULT "]
    if fault:
        markers.append(f"@ {end_ns*1000}: uvm_test_top [CFG_CHECK] expected " +
                       expected(key, False)[-1].removeprefix("RESULT ") + "\n")
    markers += [f"@ {end_ns*1000}: reporter [TEST_DONE]", f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    traces = re.findall(r"^(?:CFG_\w+|RESULT) .*$", log, re.M)
    require(traces == expected(key, fault), f"{label}: unexpected configuration or pin events")
    expected_counts = [("INFO", "5"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == expected_counts,
            f"{label}: severity counters")
    ids = {"NO_DPI_TSTNAME", "RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("CFG_CHECK")
    require(sorted(re.findall(r"^\[([^]]+)\]\s+(\d+)$", log, re.M)) == sorted((x, "1") for x in ids),
            f"{label}: report ID counts")
    errors = re.findall(r"^UVM_(?:WARNING|ERROR|FATAL) (?! *:).*$", log, re.M)
    require(len(errors) == int(fault) and all("[CFG_CHECK]" in msg and msg.startswith("UVM_ERROR ")
                                             for msg in errors), f"{label}: unexpected diagnostic")
    return traces


def pair(case, records):
    for fault in (False, True):
        check(case["id"], fault, records[int(fault)])
    require(records[0].split("\ntest.args\n")[0] == records[1].split("\ntest.args\n")[0], "Mixed builds")


def summary(case):
    return f"PASS {case['id']} {case['result']} negative_control=detected"


def audit(case):
    logs = [(ROOT / case[k]).read_bytes() for k in ("log", "faultLog")]
    manifest = json.loads((ROOT/"evidence.json").read_bytes())
    for file, data in zip(("log", "faultLog"), logs):
        require(manifest.get(case[file]) == sha(data), f"Changed log {case[file]}")
    pair(case, [data.decode("utf8") for data in logs])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("id", nargs="?", choices=["all", *IDS], default="all")
    args = parser.parse_args()
    for item in load_cases():
        if args.id in ("all", item["id"]):
            audit(item)
            print(summary(item))
