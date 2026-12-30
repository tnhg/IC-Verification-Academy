"""Check the two-clock handshake, barrier waiters, reset generation and commit times without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("bar-count", "bar-reuse", "bar-reset")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "bar_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "bar_lab", "-R", "-f", "test.args", "-sv_seed", "1")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    pinned = {
        "req_ack_sync.sv":"1b8e34a3e352880f3462e6ff60278d093d5bc0c6e72c922f63cbbb8eacd724fd",
        "twoflop_sync.sv":"abb88c8b8acf771d1073c218a3cf39b959cbb85bc139a1aef6d688ca8b020703",
        "LICENSE":"8af36f6fb1e06a2e3333906f3720fb452b0848b50db95968f7e7df8d08883db1"
    }
    vendor={name:(ROOT/"vendor"/name).read_bytes() for name in pinned}
    require({name:sha(blob) for name,blob in vendor.items()}==pinned,"Unpinned handshake RTL or MIT license")
    return {**{name: (ROOT/"src"/name).read_bytes() for name in FILES},
            **{name:vendor[name] for name in ("twoflop_sync.sv","req_ack_sync.sv")}}


def header():
    return "".join(f"SOURCE {'src' if name in FILES else 'vendor'}/{name} SHA256 {sha(data)}\n" for name, data in sources().items())


def plusargs(key, fault):
    return "-testplusarg CASE=" + key + "\n" + ("-testplusarg FAULT\n" if fault else "")


def rise_after(t,domain,steps=1):
    """Nth strictly later positive edge. Gate starts at t=3 ns or t=4 ns."""
    first,period={"s":(3,6),"d":(4,10)}[domain]
    return first+((t-first)//period+steps)*period


def expected(key,fault):
    """Derive handshake deadlines independently of the DUT; model the two validation observers."""
    duplicate=key=="bar-count" and fault
    latched=key=="bar-reuse" and fault
    interrupted=key=="bar-reset"
    rows=[f"BAR_BEGIN ns=0 case={key} fault={int(fault)} threshold=2 auto={int(not latched)}"]
    issued=delivered=cancelled=commits=early=stale=epoch=0
    launch=rise_after(12,"s")
    for turn,data in enumerate(["a1"] if key=="bar-count" else ["a1","b2"],1):
        issued+=1
        source=launch+1
        inspect=rise_after(launch,"s")+1
        dest=rise_after(launch,"d",3)
        release=rise_after(rise_after(rise_after(dest,"s",3),"d",3),"s",3)
        bypass=latched and turn>1
        rows.append(f"BAR_SRC ns={source} round={turn} epoch={epoch} data={data} busy=1")
        if bypass:
            rows.append(f"BAR_RETURN ns={source} round={turn} epoch={epoch} start_epoch={epoch} seen=0 commit=1")
            early+=1
            commits+=1
        rows.append(f"BAR_WAIT ns={inspect} round={turn} waiters={int(not bypass)} second_src={int(duplicate)}")
        if interrupted and turn==1:
            dropped=rise_after(launch,"d")+1
            epoch+=1
            cancelled+=1
            rows.append(f"BAR_DROP ns={dropped} round={turn} epoch={epoch} waiters=1")
            rows.append(f"BAR_RETURN ns={dropped} round={turn} epoch={epoch} start_epoch={epoch-1} seen=0 commit={int(fault)}")
            commits+=int(fault)
            stale+=int(fault)
            # deassert 10.5 ns later, drive at the following source falling edge + 0.1 ns
            rise=(int(dropped+10.5)//6+1)*6
            launch=rise_after(rise,"s")
            continue
        if duplicate:
            rows.append(f"BAR_RETURN ns={inspect} round={turn} epoch={epoch} start_epoch={epoch} seen=0 commit=1")
            early+=1
            commits+=1
        delivered+=1
        waiting=int(not (duplicate or bypass))
        rows.append(f"BAR_DST ns={dest+1} round={turn} epoch={epoch} data={data} busy=1 join={int(not duplicate)} waiters={waiting}")
        if waiting:
            rows.append(f"BAR_RETURN ns={dest+1} round={turn} epoch={epoch} start_epoch={epoch} seen=1 commit=1")
            commits+=1
        end=release+1
        rows.append(f"BAR_IDLE ns={end} round={turn} busy=0 received=0 waiters=0")
        launch=rise_after(release,"s")
    require(issued==delivered+cancelled and early+stale==int(fault),"Reference mismatch")
    rows.append(f"RESULT sent={issued} seen={delivered} cancelled={cancelled} committed={commits} "
                f"early={early} stale={stale} end_ns={end}")
    return rows



def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-bar-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"bar-count": 1, "bar-reuse": 2, "bar-reset": 0}[key], f"{key}: quiz")
        require(case["result"] == expected(key, False)[-1], f"{key}: wrong nominal result")
        require(case["faultResult"] == expected(key, True)[-1], f"{key}: wrong fault result")
    return items


def check(key, fault, log):
    label = key + (" fault" if fault else " normal")
    require(log.startswith(header() + "$ xvlog "), f"{label}: source hashes")
    require(re.findall(r"^\$ (.+)$", log, re.M) == [" ".join(cmd) for cmd in (*BUILD_CMDS, SIM)],
            f"{label}: commands")
    require(re.findall(r"^EXIT.*$", log, re.M) == ["EXIT 0"]*3 and log.endswith("EXIT 0\n"),
            f"{label}: exit status")
    require(not re.search(r"(?mi)^(?:ERROR|FATAL|CRITICAL WARNING):|WATCHDOG|UNKNOWN_DATA", log),
            f"{label}: simulator failure")
    traces = expected(key, fault)
    warnings = re.findall(r"^WARNING:.*$", log, re.M)
    require(len(warnings) == 1 and "[XSIM 43-4468]" in warnings[0]
            and "xlnx_uvm_package.sv" in warnings[0] and "RANDC variable" in warnings[0],
            f"{label}: simulator diagnostics")
    end_ns = int(traces[-1].split("end_ns=")[-1])
    args = plusargs(key, fault)
    markers = ["EXIT 0\n$ xelab ", "Vivado Simulator v2023.2", "Built simulation snapshot bar_lab",
               "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v2023.2 ", "# xsim {bar_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test bar_test...", "\nBAR_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(122) @ {end_ns*1000}: uvm_test_top [BAR_CHECK] invalid rendezvous for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:BAR_.*|RESULT .*)$", log, re.M)
    require(events == traces and "\n".join(traces[:-1]) + "\n" in log,
            f"{label}: timing, ownership, participant or reset mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("BAR_CHECK")
    require(sorted(re.findall(r"^\[([^]]+)\]\s+(\d+)$", log, re.M)) == sorted((x, "1") for x in ids),
            f"{label}: report ID counts")
    actual = re.findall(r"^UVM_(?:WARNING|ERROR|FATAL) (?! *:).*$", log, re.M)
    require(actual == ([message] if fault else []), f"{label}: unexpected UVM error")
    info = re.findall(r"^UVM_INFO .*?reporter \[([^]]+)\]", log, re.M)
    require(info == ["UVM/RELNOTES", "RNTST", "UVM/COMP/NAMECHECK", "TEST_DONE", "UVM/REPORT/SERVER"],
            f"{label}: unexpected UVM information records")
    return traces


def pair(case, records, archived=False):
    for fault in (False, True):
        rows = check(case["id"], fault, records[int(fault)])
        if archived:
            require(case["faultResult" if fault else "result"] == rows[-1], "Update archived result after review")
    require(records[0].split("\ntest.args\n")[0] == records[1].split("\ntest.args\n")[0], "Mixed builds")


def summary(case):
    return f"PASS {case['id']} {case['result']} negative_control=detected"


def audit(case):
    logs = [(ROOT/case[k]).read_bytes() for k in ("log", "faultLog")]
    manifest = json.loads((ROOT/"evidence.json").read_bytes())
    require(set(manifest) == {f"logs/{key}{variant}.log" for key in IDS for variant in ("", "-fault")},
            "Manifest must contain exactly three nominal/fault pairs")
    for name, data in zip(("log", "faultLog"), logs):
        require(manifest.get(case[name]) == sha(data), f"Changed log {case[name]}")
    pair(case, [data.decode("utf8") for data in logs], archived=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("id", nargs="?", choices=["all", *IDS], default="all")
    args = parser.parse_args()
    for item in load_cases():
        if args.id in ("all", item["id"]):
            audit(item)
            print(summary(item))
