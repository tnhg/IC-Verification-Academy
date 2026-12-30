"""Check the raw sample, both analysis callbacks, FIFOs and reset generation without running the simulator."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("tap-route", "tap-order", "tap-reset")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "fixture.sv"),
              ("xelab", "-L", "uvm", "fixture", "-s", "tap_lab", "-mt", "4", "-timescale", "1ns/1ps"))
SIM = ("xsim", "tap_lab", "-R", "-f", "test.args", "-sv_seed", "1")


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
    """Reconstruct the two paths from a clock-by-clock input contract."""
    A,B,C = 0xa0000000,0xa0000001,0xb0000001
    vectors=[(A,None),(B,A),(None,B)]
    if key=="tap-order":
        vectors.append((C,C))
    if key=="tap-reset":
        vectors=[(A,None),(B,None),(None,None),(A,None),(None,A)]
    dropped=key=="tap-route" and fault
    rows=[f"TAP_BEGIN ns=0 case={key} fault={int(fault)} in_links=2 out_links={1 if dropped else 2}"]
    inputs,outputs,ref,callback=[],[],[],[]
    held=None
    epoch=accepted=paired=extra=cancel=bad=0
    seen={"I":0,"O":0}
    cb_pairs=cb_extra=cb_bad=0
    fifo_pairs=fifo_bad=cross=0
    for tick,(in_word,out_word) in enumerate(vectors,1):
        ns=10*tick-5
        rst=(in_word,out_word)==(None,None)
        epoch+=int(rst)
        order="RST" if rst else "OI" if key=="tap-order" and not fault else "IO"
        rows.append(f"TAP_PIN ns={ns} tick={tick} epoch={epoch} rst={int(rst)} "
                    f"push={int(in_word is not None)} din={in_word or 0:08x} "
                    f"pop={int(out_word is not None)} dout={out_word or 0:08x} order={order}")
        if rst:
            cancel+=len(ref)
            ref.clear()
            inputs.clear()
            outputs.clear()
            if not fault:
                held=None
        else:
            if out_word is not None:
                if ref:
                    paired+=1
                    bad+=int(ref.pop(0)!=out_word)
                else:
                    extra+=1
            if in_word is not None:
                ref.append(in_word)
                accepted+=1
            for port in order:
                data=in_word if port=="I" else out_word
                if data is None:
                    continue
                seen[port]+=1
                rows.append(f"TAP_CALL ns={ns} tick={tick} port={port} data={data:08x} seen={seen[port]}")
                if port=="I":
                    inputs.append((epoch,data))
                    if key=="tap-order":
                        callback.append(data)
                else:
                    if not dropped:
                        outputs.append((epoch,data))
                    if key=="tap-order":
                        if callback:
                            cb_pairs+=1
                            cb_bad+=int(callback.pop(0)!=data)
                        else:
                            cb_extra+=1
            if key=="tap-reset":
                if outputs:
                    current=outputs.pop(0)
                    fifo_pairs+=1
                    cross+=int(held[0]!=current[0])
                    fifo_bad+=int(held[1]!=current[1])
                    held=None
                if inputs and held is None:
                    held=inputs.pop(0)
        rows.append(f"TAP_RAW ns={ns} tick={tick} accepted={accepted} paired={paired} extra={extra} "
                    f"cancel={cancel} pending={len(ref)} bad={bad}")
        rows.append(f"TAP_FIFO ns={ns} tick={tick} in_seen={seen['I']} out_seen={seen['O']} "
                    f"in_fifo={len(inputs)} out_fifo={len(outputs)}")
        if key=="tap-order":
            rows.append(f"TAP_ORDER ns={ns} tick={tick} paired={cb_pairs} extra={cb_extra} "
                        f"pending={len(callback)} bad={cb_bad}")
        if key=="tap-reset":
            rows.append(f"TAP_RESET ns={ns} tick={tick} held={int(held is not None)} "
                        f"held_epoch={held[0] if held else -1} paired={fifo_pairs} bad={fifo_bad} cross={cross}")
    require(accepted==paired+cancel+len(ref) and bad==0,"Reference path is inconsistent")
    route_err=key=="tap-route" and len(outputs)!=seen["O"]
    order_err=key=="tap-order" and (cb_pairs,cb_extra,callback,cb_bad)!=(paired,extra,ref,bad)
    reset_err=key=="tap-reset" and bool(cross or fifo_bad or inputs or outputs or held or fifo_pairs!=paired)
    require(sum([route_err,order_err,reset_err])==int(fault),"Wrong injected effect")
    rows.append(f"RESULT ticks={tick} route_bad={int(route_err)} order_bad={int(order_err)} "
                f"reset_bad={int(reset_err)} end_ns={ns+1}")
    return rows



def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-tap-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"tap-route": 1, "tap-order": 2, "tap-reset": 0}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Vivado Simulator v2023.2", "Built simulation snapshot tap_lab",
               "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v2023.2 ", "# xsim {tap_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test tap_test...", "\nTAP_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(142) @ {end_ns*1000}: uvm_test_top [TAP_CHECK] observation path disagrees for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:TAP_.*|RESULT .*)$", log, re.M)
    require(events == traces and "\n".join(traces[:-1]) + "\n" in log,
            f"{label}: sample, callback, FIFO depth or reset alignment mismatch")
    require(log.count("UVM_INFO ") == 6 and log.count("UVM_ERROR ") == 1 + int(fault),
            f"{label}: extra UVM diagnostics")
    counts = [("INFO", "4"), ("WARNING", "0"), ("ERROR", str(int(fault))), ("FATAL", "0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$", log, re.M) == counts, f"{label}: severity counters")
    ids = {"RNTST", "TEST_DONE", "UVM/COMP/NAMECHECK", "UVM/RELNOTES"}
    if fault:
        ids.add("TAP_CHECK")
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
