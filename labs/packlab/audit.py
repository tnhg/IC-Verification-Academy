"""Check each step in the UVM SPI packing path without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("pck-order", "pck-align", "pck-swap")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "pck_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "pck_lab", "-R", "-f", "test.args", "-sv_seed", "1")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    return {name: (ROOT/"src"/name).read_bytes() for name in FILES}


def header():
    return "".join(f"SOURCE src/{name} SHA256 {sha(data)}\n" for name, data in sources().items())


def plusargs(key, fault):
    return "-testplusarg CASE=" + key + "\n" + ("-testplusarg FAULT\n" if fault else "")


def expected(key, fault):
    """Independent wire format and UVM 1.2 storage model, followed by a receive-side cursor."""
    addr, payload = {"pck-order": (3, 0x96), "pck-align": (0, 1), "pck-swap": (2, 0xA7)}[key]
    msb = not (fault and key == "pck-order")
    swap = bool(fault and key == "pck-swap")
    # SPI write command is active low. Direction first, address, then value, MSB first.
    reference = f"0{addr:03b}{payload:08b}"
    raw = "".join(part if msb else part[::-1] for part in ("0",reference[1:4],reference[4:]))
    # get_bytes in UVM 1.2 collects eight bit slots per byte. A partial last byte is padded.
    chunks = [raw[i:i+8].ljust(8, "0") for i in (0,8)]
    octets = [int(x if msb else x[::-1],2) for x in chunks]
    clocks = 16 if fault and key=="pck-align" else 12
    wire = ("".join(f"{b:08b}" for b in octets)[:clocks] if key=="pck-align" else raw)
    rows = [f"PCK_BEGIN ns=6 case={key} fault={int(fault)} write=1 addr={addr} data={payload:02x} "
            f"expected={int(reference,2):03x}",
            f"PCK_STREAM ns=6 big={int(msb)} bits=12 raw={int(raw,2):03x} bytes=2 "
            f"b0={octets[0]:02x} b1={octets[1]:02x} clocks={clocks}"]
    first_bad = window = 0
    for i,bit in enumerate(wire):
        want = reference[i] if i<len(reference) else "-1"
        if bit!=want and not first_bad:
            first_bad = i+1
        window = ((window << 1) + int(bit)) & 0xfff
        rows.append(f"PCK_PIN ns={15+10*i} edge={i+1} got={bit} want={want}")
    end_ns = 10*(len(wire)+1)
    frame = wire[:12]
    bad_wire = int(wire != reference)
    rows.append(f"PCK_FRAME ns={end_ns} count={clocks} first={int(frame,2):03x} last={window:03x} "
                f"mismatch={first_bad} bad={bad_wire}")
    # Deliberately decode only the first 12 observed bits, even if the frame overran.
    def integer(field):
        return int(field if msb else field[::-1], 2)
    write = int(frame[0]=="0")
    rx_addr = integer(frame[9:] if swap else frame[1:4])
    rx_data = integer(frame[1:9] if swap else frame[4:])
    bad_rx = int((write,rx_addr,rx_data)!=(1,addr,payload))
    rows.append(f"PCK_DECODE ns={end_ns} swap={int(swap)} used=12 write={write} "
                f"addr={rx_addr} data={rx_data:02x} bad={bad_rx}")
    rows.append(f"RESULT edges={clocks} first_bad={first_bad} wire_bad={bad_wire} "
                f"decoded_bad={bad_rx} end_ns={end_ns}")
    require(bool(bad_wire or bad_rx)==bool(fault), "Inconsistent frame plan")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-pack-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"pck-order": 1, "pck-align": 2, "pck-swap": 0}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Built simulation snapshot pck_lab", "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v", "# xsim {pck_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test pack_test...", "\nPCK_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(131) @ {end_ns*1000}: uvm_test_top [PACK_CHECK] frame contract failed for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:PCK_.*|RESULT .*)$", log, re.M)
    require(events == traces and "\n".join(traces[:-1]) + "\n" in log,
            f"{label}: timing, bit order, length or field decoding mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("PACK_CHECK")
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
