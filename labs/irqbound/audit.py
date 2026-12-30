"""Check the actual time operands as well as both directions and comparison paths."""
from pathlib import Path
import hashlib
import json
import re

BASE = Path(__file__).resolve().parent
UVM = next(d/"labs/uvm" for d in BASE.parents if (d/"labs/uvm/spi/TB/irq").is_dir())
REV = "0a69f6e33df5a910764c06a2ea206d08a050562b"
IRQ = {
    "irq_if.sv": "d9b1a6bf8e528beb521683feb0dec1a95a519227cbac12b9f2778acd36cb683f",
    "irq_item.sv": "ca73fe052a1e2120c811baf94d5c167b20645c6578186a8a12667c3b227da78d",
    "irq_monitor.sv": "dc159b7cff6991b466bc48135a8588eac0e84662c62ed1aada209de6db77e441",
    "irq_pkg.svh": "ecbab052f1fd12bc27dfe0f45a4f90e34e2f84090924f99dcb025cf363c4e3d7",
}
COMMANDS = [x.split() for x in (
    "xvlog -sv -L uvm -i . TB/irq/irq_if.sv TB/irq/irq_pkg.svh probe.sv",
    "xelab -timescale 1ns/1ps -L uvm probe -s irq_lab -mt 4",
    "xsim irq_lab -sv_seed 1 -runall")]
MUT = "(m_irq_item.time_val - time_val) > timestamp_tolerance"


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def materials(fault):
    need((UVM/"spi/commit").read_text(encoding="ascii").strip()==REV,"Unexpected SPI revision")
    files = {}
    for name,stamp in IRQ.items():
        data = (UVM/"spi/TB/irq"/name).read_bytes()
        need(sha(data)==stamp, "Modified upstream "+name)
        if fault and name=="irq_item.sv":
            need(data.count(MUT.encode())==1 and MUT in data.decode().splitlines()[39],"Mutation site")
            data = data.replace(MUT.encode(),MUT.replace(" > "," >= ").encode())
        files["TB/irq/"+name] = data
    files["probe.sv"] = (BASE/"probe.sv").read_bytes()
    return files


def header(fault,files):
    variant = "fault line=40 > to >=" if fault else "normal"
    return f"SPI {REV} {variant}\n"+"".join(f"SOURCE {name} SHA256 {sha(data)}\n" for name,data in files.items())


def verify_basic(log):
    """Only the four IRQ records of the original basic_test feed the replay."""
    marker = "UVM_INFO @ 0: reporter [RNTST] Running test basic_test..."
    need(log.splitlines().count(marker)==1,"Missing SPI basic_test")
    block = log.split(marker)[1].split("UVM_INFO @ 0: reporter [RNTST]")[0]
    rows = re.findall(r"^UVM_INFO TB/irq_scoreboard.sv\((32|38)\) @ (\d+): uvm_test_top.m_irq_scb "
                      r"\[IRQ SCOREBOARD\] Got transaction\((pred|irq mon)\): asserted=([01]) "
                      r"deaserted=([01]) time_val= +(\d+)$",block,re.M)
    observed = []
    for line,t,side,a,d,stamp in rows:
        need(line==("38" if side=="pred" else "32") and t==stamp,"Archived observation time")
        observed.append((side,a+d,int(stamp)))
    need(observed==[("pred","10",156751000),("irq mon","10",156785000),
                    ("irq mon","01",179805000),("pred","01",181785000)]
         and block.count("[IRQ SCOREBOARD] Got transaction(")==4
         and block.splitlines().count("*** TEST PASSED, vectors: 2, pass: 2")==1,"Archived basic_test IRQ pair")


def vectors():
    p,t = 10_000_000,2_000_000
    yield "same",p,p,"10","10",t
    for side,direction in (("late",1),("early",-1)):
        for key,offset in (("in",-1),("edge",0),("out",1)):
            yield side+"_"+key,p,p+direction*(t+offset),"10","10",t
    for key,bits in (("asserted_only","00"),("deaserted_only","11"),("opposite","01")):
        yield key,p,p,"10",bits,t
    yield "unequal_tol",p,p+1_500_000,"10","10",1_000_000
    yield "basic_rise",156751000,156785000,"10","10",t
    yield "basic_fall",181785000,179805000,"01","01",t


def expected(fault):
    rows = ["IRQ_UNITS tolerance=2000000 rise=31 fall=32 high_flags=10 low_flags=01"]
    errors = []
    for n,(tag,p,m,p_flags,m_flags,p_tol) in enumerate(vectors(),1):
        delta = abs(m-p)
        flags_equal = p_flags==m_flags
        want_f = int(flags_equal and delta<=p_tol)
        want_r = int(flags_equal and delta<=2_000_000)
        # Fault changes only the branch where the right operand is later.
        got_f = int(want_f and not(fault and m-p==p_tol))
        got_r = int(want_r and not(fault and p-m==2_000_000))
        bad = int((got_f,got_r)!=(want_f,want_r))
        if bad:
            errors.append(n)
        count = int(not flags_equal)
        rows += [f"IRQ_INPUT id={n} tag={tag} pred_ps={p} actual_ps={m} pred_flags={p_flags} actual_flags={m_flags} "
                 f"pred_tol={p_tol} actual_tol=2000000 delta={delta}",
                 f"IRQ_RESULT id={n} f_compare={got_f} f_direct={got_f} f_count={count} r_compare={got_r} "
                 f"r_direct={got_r} r_count={count} want_f={want_f} want_r={want_r} bad={bad}"]
    need(errors==([3,6] if fault else []),"Reference")
    rows.append(f"IRQ_TOTAL rows=13 mismatches={len(errors)} first={errors[0] if errors else 0} end_ps=33")
    return rows


def check(fault,log):
    need(log.startswith(header(fault,materials(fault))+"$ xvlog "), "Source identities")
    need(re.findall(r"^\$ (.+)$",log,re.M)==[" ".join(c) for c in COMMANDS],"Commands")
    need(log.endswith("EXIT 0\n") and re.findall("^EXIT.*$",log,re.M)==["EXIT 0"]*3,"Exit status")
    markers = ["EXIT 0\n$ xelab ","Vivado Simulator v2023.2","Time Resolution for simulation is 1ps",
               "Compiling package work.irq_pkg","Compiling module work.irq_if","Compiling module work.probe",
               "Built simulation snapshot irq_lab","EXIT 0\n$ xsim ","****** xsim v2023.2 ",
               "# xsim {irq_lab} -autoloadwcfg -runall -sv_seed 1","\nUVM-1.2\n",
               "Running test irq_probe...","\nIRQ_UNITS ","\nIRQ_RESULT id=13 ","reporter [TEST_DONE]",
               "\nIRQ_TOTAL ","reporter [UVM/REPORT/SERVER]","--- UVM Report Summary ---",
               "** Report counts by severity","** Report counts by id","$finish called at time : 33 ps :", "Exiting xsim at "]
    need(all(log.count(m)==1 for m in markers) and [log.index(m) for m in markers]==sorted(log.index(m) for m in markers),
         "Incomplete or reordered run")
    reference = expected(fault)
    need(re.findall(r"^IRQ_.*$",log,re.M)==reference and "\n".join(reference[:-1]) in log,"Incorrect stimulus, units or response")
    need(not re.search(r"(?mi)^(?:ERROR|FATAL|CRITICAL WARNING):|WATCHDOG",log),"Simulation failed")
    warnings = re.findall(r"^WARNING:.*$",log,re.M)
    need(len(warnings)==1 and "[XSIM 43-4468]" in warnings[0] and "RANDC variable" in warnings[0],"Tool diagnostics")
    counts = [("INFO","4"),("WARNING","0"),("ERROR",str(int(fault))),("FATAL","0")]
    need(re.findall(r"^UVM_(\w+) +: +(\d+)$",log,re.M)==counts,"Report counts")
    ids = ["UVM/RELNOTES","RNTST","UVM/COMP/NAMECHECK","TEST_DONE"]+(["IRQ_BOUND"] if fault else [])
    need(re.findall(r"^\[([^]]+)\]\s+(\d+)$",log,re.M)==sorted((x,"1") for x in ids),"Report IDs")
    message = "UVM_ERROR probe.sv(98) @ 0: uvm_test_top [IRQ_BOUND] comparison violates inclusive time window"
    need(re.findall(r"^UVM_(?:ERROR|FATAL|WARNING) (?! *:).*$",log,re.M)==([message] if fault else []),"Unplanned UVM error")
    need(log.count("UVM_INFO ")==6 and log.count("UVM_ERROR ")==1+int(fault),"Additional reports")
    if fault:
        need(log.index("\nIRQ_TOTAL ")<log.index(message)<log.index("reporter [UVM/REPORT/SERVER]"),
             "Fault report out of order")


def status():
    return "PASS irq boundary: +/- 1 ps around 2 us, 13 inputs x 4 calls per run, mutation caught on rows 3 and 6"


def audit():
    verify_basic((UVM/"logs/spi.log").read_text(encoding="utf8"))
    pins = json.loads((BASE/"evidence.json").read_bytes())
    need(set(pins)=={"probe.sv","logs/normal.log","logs/fault.log"} and
         all(sha((BASE/path).read_bytes())==stamp for path,stamp in pins.items()),"Archive fingerprint")
    for fault,name in enumerate(("normal","fault")):
        check(bool(fault),(BASE/"logs"/(name+".log")).read_text(encoding="utf8"))


if __name__=="__main__":
    audit()
    print(status())
