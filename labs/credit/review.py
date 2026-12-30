"""Cross-check raw make/direct/UVM evidence, controls and real Verilator covergroup rows."""
from collections import Counter,deque
import csv
from pathlib import Path
import re
from zipfile import ZipFile

from checks import RTL, VERSION, VERSION_MARK, directed, expect, header
from suite import check, sha, EXTRA, SEEDS

PASS = "PASS credit full | 14 directed | UVM smoke 1 + random 11 + 6 targeted tests | covergroup 52/52 | mutations 5/5 + 5/5"
COUNTS = {202:70,1:75,2:71,3:76,4:69,5:70,6:69,7:78,8:66,9:70,10:74,
          101:8,404:37,710:11,711:11,712:19,713:54,714:24,715:24}
PASSES = [18,32,32,32,32,33,33,34,34,34,34,34,44,44,44,47,51,52,52]
MUTANTS = {
    "negative_control_original": (RTL, "SUMMARY: 12/12 directed scenarios PASSED", 0),
    "credit_decrement": ("0b4c918ccba4ac3bfd217df0e4016e947d57de803c0b710c38a365f3eb0d09bf",
                         "Illegal credit return while no credit is outstanding", -1),
    "fifo_order": ("f89bd75941928aa030b35f45517a6b9daf0c1f2187a71f09bff97a813c110201",
                   "output mismatch got 00000000/f/1 expected 10000001/f/1", 75),
    "tlast": ("768e8cf3681a77ae127067a4c938dbe110f6a1cd6ef6a1262b01c3bbd1958aba",
              "output mismatch got 10000001/f/0 expected 10000001/f/1", 16),
    "reset_pointer_retention": ("f8add18274286aaf77259d670c5312465de61c57b555086959b6e2e4f3040308",
                                "output mismatch got 00000000/0/0 expected 20000001/f/0", 8),
    "return_increment": ("59a8709496630f0017130c23f2a84a2d3af7ce9d4192d48396f29f04685720de",
                         "Timed out draining 1 expected beats", -1)}


def warnings(log):
    lines = [l for l in log.splitlines() if l.startswith("%Warning")]
    check(len(lines)==306 and sha(("\n".join(lines)+"\n").encode())==
          "2386836b9c34e6d02d90ffb701b286bc37f3e380324f5f96b3a322be8d589103","Unexpected UVM compilation diagnostics")
    check(not re.search(r"(?i)(%error|%fatal|error:|warning:|aborting)",log),"UVM build failed")


def decode(data):
    return data.decode("utf8")


def binset(data):
    fields = re.findall(rb"\x01h\x02__vlAnonCG_protocol_cg\.([^']+)' ([0-9]+)\n",data)
    values = {decode(k):int(v) for k,v in fields}
    check(len(values)==len(fields)==52 and data.count(b"\x01t\x02covergroup\x01page\x02v_covergroup/__vlAnonCG_protocol_cg\x01")==52,"Unexpected coverage schema")
    return values


def activity(text, name, seed):
    check(text.count("Running test cb_uvm_"+name+"_test...")==1 and "Accellera:1800.2:UVM:2020.3.2" in text,
          "Missing UVM test "+name)
    check(text.count("uvm_test_runner.svh:297: Verilog $finish")==1 and text.count(VERSION_MARK)==1,"UVM finish")
    check(not re.search(r"^UVM_(ERROR|WARNING|FATAL) (?!:)|%Error|%Fatal",text,re.M),"UVM diagnostics")
    check(re.findall(r"^UVM_(WARNING|ERROR|FATAL) :\s*([0-9]+)$",text,re.M)==
          [("WARNING","0"),("ERROR","0"),("FATAL","0")],"UVM severities")
    counts, = re.findall(r"\[SB_ACTIVITY\] accepted_inputs=(\d+) observed_outputs=(\d+) pending=(\d+)",text)
    got = list(map(int,counts))
    check(got==[COUNTS[seed],COUNTS[seed]-int(seed==710),0],"Activity mismatch "+str(seed))
    return got


def debug(text,seed):
    pending, inputs, dropped = deque(),[],[]
    for line in text.splitlines():
        hit = re.search(r"\[SB_(INPUT|OUTPUT)\] t=(\d+) data=([a-f0-9]+) last=([01]) q=(\d+)",line)
        if "[SB_RESET] reset at " in line:
            dropped += list(pending)
            pending.clear()
        if not hit:
            continue
        op,time,data,last,level = hit.groups()
        if op=="INPUT":
            inputs.append((data,last))
            pending.append((data,last))
        # The upstream debug message is printed before pop_front().
        check(len(pending)==int(level),"Wrong debug queue depth at "+time)
        if op=="OUTPUT":
            check(pending and pending.popleft()==(data,last),"Debug ordering "+time)
    check(not pending and len(inputs)==COUNTS[seed] and dropped==([("a0000002","0")] if seed==710 else []),
          "Unexpected flush "+str(seed))
    if seed==710:
        check("[SB_RESET] reset at 55" in text and "[SB_INPUT] t=85 data=a0000003" in text,"Reset alignment")
    if seed in (714,715):
        check(re.search(r"\[COV_BACKPRESSURE\] t=\d+ cycles=1\n",text),"One-cycle stall missing")
    return sha(str(inputs).encode())


def verify_uvm(z):
    totals = Counter()
    table = []
    streams = {}
    report = ["COMPILE 10 UVM builds, 306 reviewed width messages in each"]
    seeds = [(101,"smoke","uvm/uvm_smoke"),(202,"random","uvm/uvm_random_seed202")]
    seeds += [(s,"random","uvm/uvm_regression_seed"+str(s)) for s in SEEDS]
    seeds += [(s,name,"extra/"+str(s)) for s,name in EXTRA.items()]
    for seed,name,path in seeds:
        def blob(rel):
            return z.read(path+"/"+rel)
        text = decode(blob("run.log"))
        accepted,sent,pending = activity(text,name,seed)
        if path.startswith("extra/"):
            streams[seed] = debug(text,seed)
        else:
            cmd = decode(blob("command.txt"))
            check("tool: "+VERSION in cmd and "rtl_sha256: "+RTL in cmd and f"seed: {seed}\n" in cmd
                  and f"+UVM_TESTNAME=cb_uvm_{name}_test +ntb_random_seed={seed} +verilator+seed+{seed}" in cmd,
                  "Run arguments "+path)
            if seed in (101,202):
                check(blob("compile.status")==blob("run.status")==b"0\n","Compile/run "+path)
                warnings(text)
        values = binset(blob("coverage.dat.bins"))
        check(re.fullmatch(rb"[0-9a-f]{64}\n",blob("coverage.dat.sha256")),"Missing database fingerprint")
        if path=="uvm/uvm_random_seed202" or (path.startswith("extra/") and name=="random"):
            check(values==binset(z.read(f"uvm/uvm_regression_seed{seed}/coverage.dat.bins")),"Replay differs")
            continue
        totals.update(values)
        hit = sum(v>0 for v in totals.values())
        check(len(totals)==52 and hit==PASSES[len(table)],"Coverage step "+path)
        row = [name,seed,accepted,sent,accepted-sent,pending,hit]
        table.append(row+[v for _,v in sorted(values.items())])
        report.append(f"UVM PASS {name} seed={seed} accepted={accepted} outputs={sent} flushed={accepted-sent} pending=0 merged={hit}/52")
    check(streams[1]!=streams[2],"No stimulus diversity")
    check(totals==binset(z.read("merged.dat")) and sha(str(sorted(totals.items())).encode())==
          "ebec731803e4b97e11c5ed8ad54e2a1139085684cb06c8e1103ee62a27544678","Merged coverage totals")
    all_report = decode(z.read("console/report.log"))
    check(all_report.splitlines()[:8]==[
        "Coverage Summary:", "  line       : 28.7% ( 3739/13034)", "  toggle     : 100.0% ( 1062/ 1062)",
        "  branch     : 13.4% ( 2315/17228)", "  expr       : 19.3% (  410/ 2127)",
        "  fsm_state  : 0.0% (    0/    0)", "  fsm_arc    : 0.0% (    0/    0)",
        "  covergroup : 100.0% (   52/   52)"],"Unexpected coverage summary")
    check(re.search(rb"covergroup\s*:\s*59\.6% \(\s*31/\s*52\)",
                    z.read("uvm/uvm_regression_seed1/coverage_report.txt")),"Unexpected seed 1 coverage")
    check(b"SUMMARY: 11 PASS, 0 FAIL, seeds=202 1 2 3 4 5 6 7 8 9 10" in z.read("console/uvm-regression.log"),
          "Original regression result")
    report.extend(["ACCEPTED STREAM "+str(s)+" "+streams[s] for s in (1,2)])
    report.extend(all_report.splitlines()[:8])
    header = "test,seed,accepted,outputs,flushed,pending,merged,"+",".join(sorted(totals))
    csv_text = header+"\n"+"".join(",".join(map(str,row))+"\n" for row in table)
    return report,{"coverage.csv":csv_text.encode(),"uvm-reset.log":z.read("extra/710/run.log"),
                   "uvm-stall.log":z.read("extra/715/run.log")}

def mutants(z):
    path, = [f.rsplit("/",1)[0] for f in z.namelist() if re.fullmatch(r"uvm_mutations/\d{8}T\d{6}Z/manifest.tsv",f)]
    stamp = path.split("/")[1]
    def read(name):
        return decode(z.read(name))

    def manifest(name):
        return list(csv.DictReader(read(name).splitlines(),delimiter="\t"))

    def compile_run(subdir,digest):
        check(read(subdir+"/compile.status")=="0\n" and "rtl_sha256: "+digest+"\n" in read(subdir+"/command.txt"),
              "Mutation build "+subdir)
        warnings(read(subdir+"/run.log"))

    report = []
    direct, uv = manifest("mutations/manifest.tsv"),manifest(path+"/manifest.tsv")
    check(len(direct)==len(uv)==6,"Mutation inventory")
    for name,d,u in zip(MUTANTS,direct,uv):
        digest, reason, errors = MUTANTS[name]
        typ = "DETECTED_FUNCTIONAL" if errors else "ACTIVATED_UNDETECTED"
        for directory,r in [("mutations",d),(path,u)]:
            check(r["name"]==name and r["original_sha256"]==RTL and r["classification"]==typ
                  and sha(z.read(directory+"/sources/"+name+".sv"))==digest,"Source "+name)
        check(d["lint_rc"]=="0" and d["compiled_sha256"]==digest and d["run_rc"]==str(int(errors!=0))
              and reason in read("mutations/"+name+".log"),"Directed mutant "+name)
        check(u["compile_rc"]=="0" and u["run_rc"]==str(int(errors<0)) and u["seed"]=="909" and
              u["mutant_sha256"]==digest,"UVM mutant "+name)
        compile_run("uvm/uvm_mutation_"+stamp+"_"+name,digest)
        log = read(path+"/"+name+".run.log")
        if errors<0:
            which = 32 if name=="credit_decrement" else 43
            signature = f"creditbridge_sva.sv:{which}: Assertion failed"
            check(signature in log and log.endswith("Aborting...\n"),name)
        elif errors:
            signature = "SB_MISMATCH x"+str(errors)
            check(log.count("[SB_MISMATCH] got")==errors and VERSION_MARK in log and
                  re.search(r"^UVM_ERROR : +"+str(errors)+"$",log,re.M)
                  and re.search(r"^UVM_FATAL : +0$",log,re.M),"Mismatched failure "+name)
        else:
            signature = "clean"
            check("accepted_inputs=75 observed_outputs=75 pending=0" in log and VERSION_MARK in log
                  and re.search(r"^UVM_ERROR : +0$",log,re.M) and re.search(r"^UVM_FATAL : +0$",log,re.M),"Negative control")
        report.append(f"{typ} {name} directed_rc={d['run_rc']} uvm_compile=0 uvm_rc={u['run_rc']} signature={signature}")
    infra, = manifest(path+"/control_manifest.tsv")
    compile_run("uvm/uvm_infra_control_"+stamp,RTL)
    check(infra["control"]=="unknown_test" and infra["classification"]=="INFRASTRUCTURE_FAILURE"
          and infra["compile_rc"]==infra["run_rc"]=="0" and "UVM_FATAL @ 0: reporter [INVTST]" in
          read(path+"/infrastructure.run.log"),"Infrastructure control")
    check("Mutation summary: 5/5 functional detections; negative-control error=0" in read("console/mutation-test.log")
          and "UVM mutation summary: 5/5 functional detections; control=INFRASTRUCTURE_FAILURE" in
          read("console/uvm-mutation-test.log"),"Missing mutation summary")
    report.append("INFRASTRUCTURE_FAILURE unknown_test compile=0 uvm_rc=0 signature=INVTST")
    return report,{"uvm-order.log":z.read(path+"/fifo_order.run.log"),
                   "uvm-infra.log":z.read(path+"/infrastructure.run.log")}


def verify_full(folder):
    log = (folder/"commands.log").read_text("utf8")
    rows = iter(log.splitlines())
    header(rows)
    tasks = ["make lint","make test","make regression","make uvm-smoke UVM_SEED=101","make uvm-test UVM_SEED=202",
             "make uvm-regression UVM_SEEDS="+" ".join(map(str,SEEDS)),"make coverage UVM_SEED=1"]
    dbs = ["uvm/uvm_smoke/coverage.dat"]+[f"uvm/uvm_regression_seed{s}/coverage.dat" for s in SEEDS]
    for seed,name in EXTRA.items():
        line = (f"Vcreditbridge_uvm_top +UVM_TESTNAME=cb_uvm_{name}_test +ntb_random_seed={seed}"
                f" +verilator+seed+{seed} +CB_COV_DEBUG +CB_DEBUG")
        tasks.append(line+(" +CB_RESET_AFTER=5 +CB_RESET_CYCLES=3" if name=="reset" else ""))
        if name!="random":
            dbs.append(f"extra/{seed}/coverage.dat")
    tasks += ["verilator_coverage --write merged.dat "+" ".join(dbs),
              "verilator_coverage --report summary,hier merged.dat","make mutation-test","make uvm-mutation-test"]
    for task in tasks:
        expect(rows,"$ "+task)
        expect(rows,"EXIT 0")
    expect(rows,None)
    with ZipFile(folder/"upstream.zip") as z:
        check(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"Damaged archive")
        from databases import verify_dbs
        verify_dbs(z,folder/"databases.tar.xz")
        directed(z)
        uv,files = verify_uvm(z)
        mt,more = mutants(z)
    return log+"\n"+"\n".join(uv+mt)+"\n",{**files,**more}


def full_verdict(folder,log):
    lines,files = verify_full(folder)
    for name,data in files.items():
        (folder/name).write_bytes(data)
    log.write(lines)
    return PASS
