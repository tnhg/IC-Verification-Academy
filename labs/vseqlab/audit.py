"""Check the two FIFO agents, UVM sequence lifetime, RTL sampling and coordination contract."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
IDS = ("vsq-ready", "vsq-join", "vsq-stop")
FILES = ("fixture.sv", *(key + ".sv" for key in IDS))
UPSTREAM = next(p/"labs/uvm/async" for p in ROOT.parents if (p/"labs/uvm/async/commit").is_file())
REV = "00e88d7953ab3ec5e8b3f91d53b68b8742597903"
PINNED = {
    "rtl/sync_2ff.sv": "5e132a54dfd9595ed798d391baf4a649df636fdff597bc6220c67d5e920f9823",
    "rtl/async_fifo.sv": "a5c7ced130e766ae0581a737ba321305658acb0641b3f896e22e3c4e5b57ff1d",
    "tb/uvm/fifo_if.sv": "69262c3f702fe6ea176b3142c6c9e3960edea514ba6f3d7b37fae5cf82558ce3",
    "tb/uvm/fifo_pkg.sv": "7428e644a8af70debb3ab5bb57e95c4aec8518865ccf3c40e57a659efa967b10",
    "tb/uvm/fifo_items.svh": "4696ecf63b7b571c69c5bd2b0bed6152697b24428d94919b56facc735c24f48a",
    "tb/uvm/fifo_wr_agent.svh": "6a9712147b6c731fe69d401fa8e44bbde398be6abf649cb0eade74fa85ed015a",
    "tb/uvm/fifo_rd_agent.svh": "82082f742f0d266ecc69829323dfbfbfe6233d90012f56c230684d3d645d1e01",
    "tb/uvm/fifo_scoreboard.svh": "4fa89df7a176c9ce7b25cb347ad9feb563f23b544462af7720bbb462dc514bc9",
    "tb/uvm/fifo_env.svh": "014b69265695920f53beada7c6895acf728718ab1b6279572bb6fcbea4ea04aa",
    "tb/uvm/fifo_seqs.svh": "2b3278bddcae5d9455991c57e782ca36906bc182af12f1c37112d6f6cb600c2f",
    "tb/uvm/fifo_tests.svh": "f0fdf17c2387637b51dcf085bd068c253fba8bd74addfcfdf8d00b89485f9fd4"
}
BUILD_CMDS = (("xvlog", "-sv", "-L", "uvm", "-i", "tb/uvm", "rtl/sync_2ff.sv", "rtl/async_fifo.sv",
               "tb/uvm/fifo_if.sv", "tb/uvm/fifo_pkg.sv", "fixture.sv"),
              ("xelab", "-timescale", "1ns/1ps", "-L", "uvm", "fixture", "-s", "vsq_lab", "-mt", "4"))
SIM = ("xsim", "vsq_lab", "-R", "-f", "test.args", "-sv_seed", "1")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    require((UPSTREAM/"commit").read_text(encoding="ascii").strip()==REV,"Upstream async FIFO revision")
    raw = {name:(UPSTREAM/name).read_bytes() for name in PINNED}
    require({name:sha(data) for name,data in raw.items()} == PINNED,"Modified asynchronous FIFO sources")
    return {**{name: (ROOT/"src"/name).read_bytes() for name in FILES}, **raw}


def header():
    return "".join(f"SOURCE {'src' if path in FILES else 'async'}/{path} SHA256 {sha(blob)}\n"
                   for path,blob in sources().items()) + f"PROJECT async {REV}\n"


def plusargs(key, fault):
    return "-testplusarg CASE=" + key + "\n" + ("-testplusarg FAULT\n" if fault else "")


def next_edge(at, period, count=1):
    """First positive edge strictly after at; clocks start low."""
    offset=period//2
    return offset+((at-offset)//period+count)*period


def expected(key, fault):
    """Model one write, optional attempted empty read, state checks and recovery."""
    ready = key=="vsq-ready"
    stop = key=="vsq-stop"
    empty_attempt = ready and fault
    started = 31
    # Original drivers poll until a grant and wait one further clocking event.
    w_done = next_edge(started,10,2)
    write = next_edge(w_done,10)
    child = w_done+1 if ready else started
    # Two synchronizer stages and the registered empty flag. The next pre-edge
    # sample is the first nonempty observation. No rclk edge coincides with wclk.
    visible = next_edge(write,16,4)
    issue = visible+1
    r_done = next_edge(issue,16,2)
    read = next_edge(r_done,16)
    events = []
    def log(at, tag, fields=""):
        events.append((at, f"VSQ_{tag} ns={at}"+(" "+fields if fields else "")))
    log(started,"BEGIN",f"case={key} fault={int(fault)}")
    log(child,"CHILD",f"child=reader wait_ready={int(not empty_attempt)} parked={int(stop)}")
    log(w_done,"DONE","child=writer")
    log(write,"WRITE","data=a1 full=0")
    log(visible,"VISIBLE","empty=0")
    actor = "recovery" if empty_attempt or stop else "reader"
    log(issue,"ISSUE",f"child={actor} empty=0")
    log(r_done,"DONE",f"child={actor}")
    log(read,"READ","empty=0 accepted=1 data=a1")
    if empty_attempt:
        first_done = next_edge(child,16,2)
        first_read = next_edge(first_done,16)
        require(first_read<visible,"First attempt must see empty")
        log(child,"ISSUE","child=reader empty=1")
        log(first_done,"DONE","child=reader")
        log(first_read,"READ","empty=1 accepted=0 data=--")
    if ready:
        decide = first_read+1 if fault else read+1
        want,got = 1,int(not fault)
        parent = r_done if fault else decide
    elif stop:
        log(started+31,"KILL","child=reader")
        decide = started+32
        want,got = 0,int(fault)
        parent = r_done
    else:
        decide = min(w_done,r_done) if fault else max(w_done,r_done)
        want,got = int(decide>=max(w_done,r_done)),1
        parent = r_done+1
    finished = not stop and (ready or decide>=r_done)
    log(decide,"RULE",f"w_finished=1 r_finished={int(finished)} r_stopped={int(stop)} "
        f"want={want} got={got} bad={int(want!=got)}")
    if actor=="recovery":
        log(decide,"RECOVER")
        log(decide,"CHILD","child=recovery wait_ready=1 parked=0")
    log(parent,"RETURN","parent_finished=1")
    rows = [line for _,line in sorted(events,key=lambda e:e[0])]
    rows.append(f"RESULT write=1 read=1 ignored={int(empty_attempt)} matched=1 pending=0 bad={int(want!=got)} end_ns=250")
    return rows


def load_cases():
    items = json.loads((ROOT/"cases.json").read_bytes())
    require([c["id"] for c in items] == list(IDS), "Exercise order/identity")
    for case in items:
        key = case["id"]
        require(case["lesson"] == "uvm-vseq-" + key[4:], f"{key}: lesson ID")
        require(case["file"] == f"src/{key}.sv" and case["log"] == f"logs/{key}.log"
                and case["faultLog"] == f"logs/{key}-fault.log", f"{key}: file paths")
        require(case["why"] and case["question"] and case["title"] and
                len(case["options"]) == len(set(case["options"])) == 3 and
                case["answer"] == {"vsq-ready": 1, "vsq-join": 0, "vsq-stop": 2}[key], f"{key}: quiz")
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
    markers = ["EXIT 0\n$ xelab ", "Vivado Simulator v2023.2", "Compiling package work.fifo_pkg","Compiling module work.async_fifo_default","Built simulation snapshot vsq_lab",
               "EXIT 0\ntest.args\n" + args + "$ xsim ",
               "****** xsim v2023.2 ", "# xsim {vsq_lab} " + " ".join(args.split()) + " -autoloadwcfg -runall -sv_seed 1\n",
               "\nUVM-1.2\n", "Running test virtual_test...", "\nVSQ_BEGIN ",
               f"@ {end_ns*1000}: reporter [TEST_DONE]", "\nRESULT "]
    message = f"UVM_ERROR fixture.sv(146) @ {end_ns*1000}: uvm_test_top [VSQ_CHECK] incorrect coordination for {key}"
    if fault:
        markers.append(message + "\n")
    markers += [f"@ {end_ns*1000}: reporter [UVM/REPORT/SERVER]",
                "--- UVM Report Summary ---", "** Report counts by severity", "** Report counts by id",
                f"$finish called at time : {end_ns} ns :", "Exiting xsim at "]
    require(all(log.count(k) == 1 for k in markers) and
            [log.index(k) for k in markers] == sorted(log.index(k) for k in markers),
            f"{label}: incomplete or reordered run")
    events = re.findall(r"^(?:VSQ_.*|RESULT .*)$", log, re.M)
    require(events==traces and "\n".join(traces[:-1])+"\n" in log, f"{label}: flow, value, state or edge mismatch")
    require(log.count("UVM_INFO ")==11 and log.count("UVM_ERROR ")==1+int(fault), f"{label}: extra diagnostics")
    counts = [("INFO","9"),("WARNING","0"),("ERROR",str(int(fault))),("FATAL","0")]
    require(re.findall(r"^UVM_(\w+)\s*:\s*(\d+)$",log,re.M)==counts,f"{label}: severity counters")
    ids = {"RNTST":"1","TEST_DONE":"1","UVM/COMP/NAMECHECK":"1","UVM/RELNOTES":"1",
           "SB":"1","RDMON":"2","WRMON":"2"}
    if fault:
        ids["VSQ_CHECK"]="1"
    require(re.findall(r"^\[([^]]+)\]\s+(\d+)$",log,re.M)==sorted(ids.items()),f"{label}: report IDs")
    actual = re.findall(r"^UVM_(?:WARNING|ERROR|FATAL) (?! *:).*$", log, re.M)
    require(actual == ([message] if fault else []), f"{label}: unexpected UVM error")
    info = re.findall(r"^UVM_INFO .*?reporter \[([^]]+)\]", log, re.M)
    require(info == ["UVM/RELNOTES", "RNTST", "UVM/COMP/NAMECHECK", "TEST_DONE", "UVM/REPORT/SERVER"],
            f"{label}: unexpected UVM information records")
    empty = key=="vsq-ready" and fault
    coverage,cross = ("100.0","100.0") if empty else ("91.7","75.0")
    stats = [
        f"UVM_INFO tb/uvm/fifo_rd_agent.svh(99) @ 250000: uvm_test_top.env.ragt.mon [RDMON] reads accepted=1 ignored(empty)={int(empty)}  coverage={coverage}%",
        f"UVM_INFO tb/uvm/fifo_rd_agent.svh(102) @ 250000: uvm_test_top.env.ragt.mon [RDMON]   cp_rinc=100.0% cp_rempty=100.0% x_inc_empty={cross}%",
        "UVM_INFO tb/uvm/fifo_scoreboard.svh(58) @ 250000: uvm_test_top.env.sb [SB] matches=1 mismatches=0 peak_occupancy(model)=1",
        "UVM_INFO tb/uvm/fifo_wr_agent.svh(110) @ 250000: uvm_test_top.env.wagt.mon [WRMON] writes accepted=1 dropped(full)=0  coverage=56.2%",
        "UVM_INFO tb/uvm/fifo_wr_agent.svh(113) @ 250000: uvm_test_top.env.wagt.mon [WRMON]   cp_winc=100.0% cp_wfull=50.0% x_inc_full=50.0% cp_data=25.0%"]
    require("\n".join([traces[-1]]+([message] if fault else [])+stats)+"\n" in log,f"{label}: project reports")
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
