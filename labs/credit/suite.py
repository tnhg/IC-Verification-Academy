"""Execute the pinned upstream scripts in a fresh, private simulation directory."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

from runtime import ROOT, VERSION, stage

META = json.loads((ROOT/"source.json").read_bytes())
SEEDS = (202, *range(1,11))
EXTRA = {404:"coverage_stress", 710:"reset", 711:"credit_return", 712:"coverage_target",
         713:"coverage_cross", 714:"backpressure_one", 715:"backpressure_one", 1:"random", 2:"random"}
COVER = b"\x01t\x02covergroup\x01"
PROBE = ["verilator","--binary","--assert","--timing","-j","4","--top-module","probe",
         "-MAKEFLAGS","-s","rtl/credit_bridge.sv","assertions/creditbridge_assertions.sv","probe.sv"]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return sha256(data).hexdigest()


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="50c9969643021d95369889e5963243a6d9277a04fa87a6ad1f04c5e5ff6e50a0",
          "Source manifest")
    src = ROOT/"vendor/credit"
    check({f.relative_to(src).as_posix() for f in src.rglob("*") if f.is_file()}==set(META["files"]),
          "Unexpected source tree")
    for name, digest in META["files"].items():
        data = (src/name).read_bytes()
        check(sha(data)==digest,"Changed upstream file "+name)
        yield name, data


def prepare(work, log):
    print(META["repo"]+" @ "+META["commit"], file=log)
    print(datetime.now(timezone.utc).isoformat(), file=log)
    project = work/"credit"
    for name, data in sources():
        f = project/name
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(data)
        if name.endswith(".sh"):
            f.chmod(0o755)
    env = stage(work,log)
    for name, expected in [("verilator",VERSION),("verilator_coverage",VERSION),("z3","Z3 version 4.13.3 - 64 bit"),
                           ("g++","x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0")]:
        version = subprocess.check_output([name,"--version"],env=env,cwd=work,timeout=20,text=True).splitlines()[0]
        check(version==expected,"Unexpected "+name+": "+version)
        print(name,version,file=log)
    return env, project


def execute(args, cwd, env, limit, path, code=0):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("wb") as fp:
        child = subprocess.Popen(args,cwd=cwd,env=env,stdout=fp,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            child.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid,signal.SIGKILL)
            child.wait()
            raise
    if child.returncode!=code:
        raise ValueError(path.name+" exit "+str(child.returncode)+" "+path.read_bytes()[-700:].decode("utf8","replace"))


def upstream(project, env, log, full):
    results = project/"results/latest"
    summaries = results/"console"

    def make(name, *args, limit=600):
        cmd = ["make",name,*args]
        print("Running",name,flush=True)
        print("$ "+" ".join(cmd),file=log,flush=True)
        path = summaries/(name+".log")
        execute(cmd,project,env,limit,path)
        print("EXIT 0",file=log,flush=True)

    make("lint")
    make("test")
    make("regression")
    if full:
        make("uvm-smoke","UVM_SEED=101")
        make("uvm-test","UVM_SEED=202")
        make("uvm-regression","UVM_SEEDS="+" ".join(map(str,SEEDS)),limit=1000)
        make("coverage","UVM_SEED=1")
        exe = Path(env["BUILD_ROOT"])/"obj_uvm_smoke/Vcreditbridge_uvm_top"
        databases = ["uvm/uvm_smoke/coverage.dat"]+[f"uvm/uvm_regression_seed{s}/coverage.dat" for s in SEEDS]
        for seed, name in EXTRA.items():
            args = [str(exe),"+UVM_TESTNAME=cb_uvm_"+name+"_test",f"+ntb_random_seed={seed}",
                    f"+verilator+seed+{seed}","+CB_COV_DEBUG","+CB_DEBUG"]
            if name=="reset":
                args += ["+CB_RESET_AFTER=5","+CB_RESET_CYCLES=3"]
            wd = results/"extra"/str(seed)
            wd.mkdir(exist_ok=True,parents=True)
            print("$ Vcreditbridge_uvm_top "+" ".join(args[1:]),file=log,flush=True)
            execute(args,wd,env,120,wd/"run.log")
            print("EXIT 0",file=log)
            if name!="random":
                databases.append(f"extra/{seed}/coverage.dat")
        for name,args in [("merge",["--write","merged.dat",*databases]),("report",["--report","summary,hier","merged.dat"])]:
            print("$ verilator_coverage "+" ".join(args),file=log,flush=True)
            execute(["verilator_coverage",*args],results,env,240,summaries/(name+".log"))
            print("EXIT 0",file=log)
        make("mutation-test",limit=1050)
        make("uvm-mutation-test",limit=4700)
    return results


def pack(results, output):
    # All log text and coverage rows are retained. The per-run binary databases
    # travel in a separate compressed archive for efficient offline review.
    with ZipFile(output,"w",compression=ZIP_DEFLATED) as out:
        for f in sorted(results.rglob("*")):
            if f.is_file():
                name = f.relative_to(results).as_posix()
                if f.suffix==".dat" and f.name!="merged.dat":
                    data = f.read_bytes()
                    out.writestr(name+".sha256",sha(data)+"\n")
                    out.writestr(name+".bins",b"".join(r+b"\n" for r in data.split(b"\n") if COVER in r))
                else:
                    out.write(f,name)
