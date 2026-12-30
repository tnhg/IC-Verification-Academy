"""Independent semantic verifier for the fixed XSim 2023.2 ALU experiment.

Replay the logged command prefix from the seed-1 input fixtures. The remaining
commands have aggregate evidence only. No simulator, temporary run or network
access is needed to check the archive.
"""
from pathlib import Path
from hashlib import sha256
from itertools import zip_longest
import re

BASE = Path(__file__).resolve().parent
UVM = BASE.parent / "uvm"
COMMIT = "b64fdf16bda2dfb3ab7eff975551c45f1d624c5c"
MODES = ("base", "inline", "side")
TESTS = ("add_test", "random_test")
STATES = ("normal", "fault")
NAMES = {f"{m}.{s}.{k}.log" for m in MODES for s in STATES for k in ("build", *TESTS)}
PLUS = "bus.cmd.a + bus.cmd.b"
MINUS = "bus.cmd.a - bus.cmd.b"
# Input only, measured with the fixed build. Do not treat the seed as independent
# of design hierarchy. Operation values follow alu_pkg.svh, not ALU_TRACE (which
# omits op). Each tuple is (opcode, unsigned byte A, unsigned byte B).
PREFIX = {
    (False, "add_test"): ((0,206,198),(0,255,160),(0,66,81),(0,208,47),(0,161,111)),
    (False, "random_test"): ((2,125,124),(0,227,145),(2,81,208),(3,161,111),(2,227,192)),
    (True, "add_test"): ((0,109,107),(0,26,98),(0,232,1),(0,60,5),(0,32,161)),
    (True, "random_test"): ((0,247,109),(0,18,248),(0,1,60),(1,32,161),(2,9,162)),
}
# Counts are in ADD, AND, XOR, MUL order. Coverage and finish are observed
# aggregates, not computed from the first five samples.
AGGREGATES = {
    (False, "add_test"): ((10000,0,0,0),"74.50",300475),
    (True, "add_test"): ((10000,0,0,0),"74.50",300475),
    (False, "random_test"): ((2442,2759,2523,2276),"94.17",345995),
    (True, "random_test"): ((2367,2362,2605,2666),"95.50",353755),
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(data):
    return sha256(data).hexdigest()


def original():
    root = UVM / "alu"
    need((root/"commit").read_text(encoding="ascii").strip() == COMMIT, "ALU revision")
    files = {p.relative_to(root).as_posix():p.read_bytes() for part in ("rtl","tb")
             for p in (root/part).rglob("*") if p.is_file()}
    files["lab_probe.sv"] = (UVM/"checks/alu.sv").read_bytes()
    fingerprint = "\n".join(f"SHA256 {digest(data)} {p}" for p,data in sorted(files.items()))
    need(len(files) == 16 and digest(fingerprint.encode()) ==
         "f96d0d2440bd5e5da96ad8feb05a0a1a5bf06d312937e1b9eb039223f49a446c",
         "Changed upstream RTL, testbench or original ALU checker")
    files["trace.sv"] = (BASE/"trace.sv").read_bytes()
    need(digest(files["trace.sv"]) == "805dd015459f056b8483a791c684ec5071babc3bd946db936c5b1d1a1823206b",
         "Changed passive observer")
    return files


def manifest(files, mode, fault, old=False):
    """Rebuild exact compilation inputs, independently of the launcher."""
    parts = dict(files)
    if mode != "side":
        del parts["trace.sv"]
    if mode == "inline":
        # Only two inserted lines. Preserve the checker's mixed line endings.
        src = parts["lab_probe.sv"].splitlines(keepends=True)
        need(src[19].strip() == b"b = `ALU.cmd.b;" and src[32].strip().startswith(b"if (`ALU.res"),
             "Unexpected inline insertion points")
        src.insert(32, b'        if (n<5) $display("AT_RES ns=%0d id=%0d done=%b result=%04h",$time,n+1,`ALU.done,`ALU.res);\n')
        src.insert(20, b'        if (n<5) $display("AT_REQ ns=%0d id=%0d op=%0d a=%0d b=%0d",$time,n+1,`ALU.cmd.op,a,b);\n')
        parts["lab_probe.sv"] = b"".join(src)
    if fault:
        rtl = parts["rtl/alu.sv"]
        need(rtl.count(PLUS.encode()) == 1, "ALU mutation site")
        rtl = rtl.replace(PLUS.encode(), MINUS.encode())
        # The original Windows project used text output (CRLF). This experiment
        # replaces the expression bytewise and keeps the upstream LF.
        parts["rtl/alu.sv"] = rtl.replace(b"\n",b"\r\n") if old else rtl
    return [("" if old else "SHA256 ") + f"{digest(data)} {p}" for p,data in sorted(parts.items())]


def build(files, mode, state, old=False):
    side, fault = mode=="side", state=="fault"
    snap = "uvm_lab" if old else "alu_lab"
    paths = {"tb/alu_pkg.svh":"", "rtl/alu.sv":"alu", "tb/alu_if.sv":"",
             "tb/alu_tb_top.sv":"alu_tb_top", "lab_probe.sv":"lab_probe"}
    if side:
        paths["trace.sv"] = "first_commands"
    if old:
        rows = [f"project=alu commit={COMMIT}"]
        if fault:
            rows.append(f"NEGATIVE CONTROL rtl/alu.sv: {PLUS} -> {MINUS}")
    else:
        rows = [f"ALU {COMMIT} {mode}.{state}"]
    rows += manifest(files,mode,fault,old)
    rows.append("$ xvlog -sv -L uvm -i tb " + " ".join(paths))
    for name, module in paths.items():
        rows.append(f'INFO: [VRFC 10-2263] Analyzing SystemVerilog file "<work>/{name}" into library work')
        if module:
            rows.append("INFO: [VRFC 10-311] analyzing module " + module)
    if not old:
        rows.append("EXIT 0")
    elab = ("xelab -timescale 1ns/1ps -L uvm alu_tb_top lab_probe" + (" first_commands" if side else "")
            + f" -s {snap} --debug off -mt 4")
    rows += ["$ "+elab, "Vivado Simulator v2023.2",
             "Copyright 1986-2022 Xilinx, Inc. All Rights Reserved.",
             "Copyright 2022-2023 Advanced Micro Devices, Inc. All Rights Reserved.",
             "Running: "+elab, "Using 4 slave threads.", "Starting static elaboration",
             "Pass Through NonSizing Optimizer", "Completed static elaboration",
             "Starting simulation data flow analysis",
             "WARNING: [XSIM 43-4468] File : <uvm>/xlnx_uvm_package.sv, Line : 25994, "
             "RANDC variable size more than 8 bits. This will be treated as a RAND variable instead.",
             "Completed simulation data flow analysis", "Time Resolution for simulation is 1ps",
             "Compiling package uvm.uvm_pkg", "Compiling package std.std", "Compiling package work.alu_pkg"]
    modules = ["cb","alu_if","alu","alu_tb_top","lab_probe"] + (["first_commands"] if side else [])
    rows += ["Compiling module work."+name for name in modules]
    rows.append("Built simulation snapshot "+snap)
    if not old:
        rows.append("EXIT 0")
    return rows


def replay(mode, state, test):
    """Model the one-in-flight protocol at the original probe's rising edges."""
    side, fault = mode=="side", state=="fault"
    kind = "PIN" if side else "AT"
    rows, seen = [], [0]*4
    start = 45  # cb sees reset released at 35 ns, output #1, accepted at next rising edge.
    failed = False
    for i,(op,a,b) in enumerate(PREFIX[side,test],1):
        seen[op] += 1
        gold = (a+b, a&b, a^b, a*b)[op]
        result = (a-b)&0xffff if fault and op==0 else gold
        done = start + (30 if op==3 else 10)
        if mode != "base":
            rows.append(f"{kind}_REQ ns={start} id={i} op={op} a={a} b={b}")
            obs = done-5 if side else done
            rows.append(f"{kind}_RES ns={obs} id={i} done=1 result={result:04x}")
        if gold != result:
            failed = True
            line = 35 if mode=="inline" else 33
            rows += [f"Fatal: PROBE_FAIL expected {gold:04x} got {result:04x}",
                     f"Time: {done} ns  Iteration: 0  Process: /lab_probe/Always12_313  "
                     f"Scope: lab_probe  File: <work>/lab_probe.sv Line: {line}",
                     f"$finish called at time : {done} ns", "exit"]
            break
        rows.append(f"ALU_TRACE sample={i} a={a} b={b} result={result}")
        start = done + 20
    need(failed == fault, "Reference fault must be exposed within the observed prefix")
    totals,coverage,end = AGGREGATES[side,test]
    if fault:
        totals = tuple(seen)
    else:
        need(sum(totals)==10000 and all(a<=b for a,b in zip(seen,totals)), "Aggregate counts")
        # A depth-one FIFO permits the last put when the driver fetches #9999.
        # Multiplications among the last two do not delay this put. Those two
        # opcodes are not logged, so check the possible range as well as the
        # measured finish time (including base_tester's 500 ns tail).
        need(35 + 9998*30 + 20*totals[3] + 500 - end in (0,20,40), "Invalid simulated finish")
        rows += report(test,end,coverage)
    accepted = sum(totals)
    checked = accepted - int(fault)
    add,band,xor,mul = totals
    rows.append(f"ALU_CHECK n={checked} add={add} and={band} xor={xor} mul={mul} pending={int(fault)}")
    if side:
        rows.append(f"PIN_TOTAL accepted={accepted} returned={accepted}")
    if not fault:
        rows += [f'$finish called at time : {end} ns : File "<uvm>/xlnx_uvm_package.sv" Line 18699', "exit"]
    return rows


def report(test,end,coverage):
    env,loc,msg = (("env_h",17,"add_test FINISHED") if test=="add_test"
                   else ("env",16,"Random Test Finished"))
    ps = end*1000
    path = "UVM_INFO <uvm>/xlnx_uvm_package.sv"
    rows = [f"{path}(19968) @ {ps}: reporter [TEST_DONE] 'run' phase is ready to proceed to the 'extract' phase",
            f"UVM_INFO tb/alu_classes/coverage.svh(44) @ {ps}: uvm_test_top.{env}.coverage_h [coverage] Coverage is: {coverage}%",
            f"UVM_INFO tb/alu_classes/scoreboard.svh(42) @ {ps}: uvm_test_top.{env}.scoreboard_h [scoreboard] Test PASS: 10000/10000",
            f"UVM_INFO tb/alu_classes/{test}.svh({loc}) @ {ps}: uvm_test_top [{test}] {msg}",
            f"{path}(13673) @ {ps}: reporter [UVM/REPORT/SERVER]",
            "--- UVM Report Summary ---", "** Report counts by severity",
            "UVM_INFO :    8", "UVM_WARNING :    0", "UVM_ERROR :    0", "UVM_FATAL :    0",
            "** Report counts by id"]
    ids = ["NO_DPI_TSTNAME","RNTST","TEST_DONE","UVM/COMP/NAMECHECK","UVM/RELNOTES",test,"coverage","scoreboard"]
    return rows + [f"[{tag}]     1" for tag in sorted(ids)]


def run(mode,state,test,old=False):
    snap = "uvm_lab" if old else "alu_lab"
    path = "UVM_INFO <uvm>/xlnx_uvm_package.sv"
    rows = ["plus.args" if old else f"ALU {COMMIT} {mode}.{state} {test}",
            f"-testplusarg UVM_TESTNAME={test}", f"$ xsim {snap} -sv_seed 1 -runall -f plus.args",
            "****** xsim v2023.2 (64-bit)", "<XSim release banner>",
            f"source xsim.dir/{snap}/xsim_script.tcl",
            f"# xsim {{{snap}}} -testplusarg UVM_TESTNAME={test} -autoloadwcfg -runall -sv_seed 1",
            "Time resolution is 1 ps", "run -all", f"{path}(18601) @ 0: reporter [UVM/RELNOTES]",
            "-"*64, "UVM-1.2", "<UVM release banner>",
            f"{path}(18648) @ 0: reporter [NO_DPI_TSTNAME] UVM_NO_DPI defined--getting UVM_TESTNAME directly, without DPI",
            f"UVM_INFO @ 0: reporter [RNTST] Running test {test}...",
            f"{path}(20867) @ 0: reporter [UVM/COMP/NAMECHECK] This implementation of the component name checks requires DPI to be enabled"]
    rows += replay(mode,state,test)
    rows.append("INFO: [Common 17-206] Exiting xsim")
    if old:
        rows.append("DETECTED intentional fault | PROBE_FAIL expected" if state=="fault" else
                    f"PASS {test} | verified 10000 values and latencies")
    else:
        rows.append("EXIT 0")
    return rows


# Fingerprint only the XSim version/build and UVM release notices. All simulated
# values, commands, counts, reports and source hashes are checked separately.
BANNERS = {
    "  **** SW Build ": (5, "500a5dd79b5546c792583bfbc1a30df0407a84dd72279bc03e767f6206e5a303", "XSim"),
    "(C) 2007-2014 Mentor ": (12, "9ed97558d962305713b705b96147ab541371dfae7df72064941f8dca32f6c0f2", "UVM"),
}


def rows(text, old=False):
    need(not re.search(r"(?m)^(?:<\w+ release banner>|INFO: \[Common 17-206\] Exiting xsim)\s*$", text),
         "Missing tool banner or timestamp")
    if old:
        text = re.sub(r"(?m)[A-Z]:/[^\n\"]+?/\.build/alu-[\w-]+/", "<work>/", text)
        text = re.sub(r"(?m)^Running: [^\n]+?/xelab\.exe ", "Running: xelab ", text)
        text = re.sub(r"(?m)[A-Z]:[^\n ]*?xlnx_uvm_package\.sv", "<uvm>/xlnx_uvm_package.sv", text)
    text = re.sub(r"(?m)(File : )/proj/\S+/xlnx_uvm_package\.sv,", r"\1<uvm>/xlnx_uvm_package.sv,", text)
    text = re.sub(r"(?m)^(INFO: \[Common 17-206\] Exiting xsim) at [A-Za-z]{3} [A-Za-z]{3} +\d{1,2} "
                  r"\d\d:\d\d:\d\d \d{4}\.\.\.$", r"\1", text)
    data = [s.rstrip() for s in text.splitlines() if s.strip()]
    result = []
    i = 0
    while i<len(data):
        line = data[i]
        for prefix,(size,stamp,name) in BANNERS.items():
            if line.startswith(prefix):
                need(digest("\n".join(data[i:i+size]).encode()) == stamp, f"Invalid {name} release banner")
                result.append(f"<{name} release banner>")
                i += size
                break
        else:
            result.append(line)
            i += 1
    return result


def check(name,text,expected,old=False):
    for n,(got,want) in enumerate(zip_longest(rows(text,old),expected),1):
        if got != want:
            raise ValueError(f"{name}: record {n} expected {want!r}, got {got!r}")


def plans(files):
    fresh, archive = {}, {}
    for mode in MODES:
        for state in STATES:
            key = mode+"."+state+"."
            fresh[key+"build.log"] = build(files,mode,state)
            for t in TESTS:
                fresh[key+t+".log"] = run(mode,state,t)
    for state in STATES:
        legacy = build(files,"base",state,old=True)
        legacy += run("base",state,"add_test",old=True)
        if state=="normal":
            legacy += run("base",state,"random_test",old=True) + ["PASS ALL"]
        archive[state] = legacy
    return fresh,archive


def verify(logs,legacy,expected):
    fresh, archived = expected
    need(set(logs)==NAMES, "Expected six builds and twelve test transcripts")
    need(set(legacy)==set(STATES), "Original ALU archive missing")
    for key, plan in archived.items():
        check("original "+key,legacy[key],plan,old=True)
    for key, plan in fresh.items():
        check(key,logs[key],plan)
    # Explicit paired cross-check on the measured rows, in addition to the
    # reference model. Different tests cannot rescue one another's evidence.
    def common(text):
        return [line for line in text.splitlines() if line.startswith(("ALU_TRACE ","ALU_CHECK ","Fatal: "))]
    for state in STATES:
        original_rows = []
        for test in TESTS:
            base,inline,side = (common(logs[f"{mode}.{state}.{test}.log"]) for mode in MODES)
            need(base==inline and side!=base, f"Unexpected probe relation: {state} {test}")
            if state=="normal" or test=="add_test":
                original_rows.extend(base)
        need(original_rows==common(legacy[state]), "Original ALU archive mismatch: "+state)
    return True


def read(folder):
    logs = {p.name:p.read_text(encoding="utf8") for p in Path(folder).glob("*.log")}
    legacy = {"normal":(UVM/"logs/alu.log").read_text(encoding="utf8"),
              "fault":(UVM/"faults/alu.fault.log").read_text(encoding="utf8")}
    return logs,legacy


def audit(folder=BASE/"logs"):
    logs,legacy = read(folder)
    return verify(logs,legacy,plans(original()))


if __name__=="__main__":
    audit()
    print("PASS aluprobe: 6 builds, 12 test transcripts, 2 original ALU logs")
