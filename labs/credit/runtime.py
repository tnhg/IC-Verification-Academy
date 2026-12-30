"""Prepare Verilator 5.052 and UVM 2020.3.2 privately. No system installation."""
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".runs/packages"
ARCHIVES = {
    "verilator": ("verilator/verilator", "ea338be98e1e838d3518809ce8899f85a009963c",
                  "388d1183396e311dc161db9c7353ae181f345dcb12c8f81fa1107213b9bdba3e"),
    "uvm": ("verilator/uvm", "1eab10a7995c7846dcad7305b995ddb265880433",
            "31ada030b3e28197d18f9d0c764d03e17fc398589167181800beec7f63da27df"),
}
VERSION = "Verilator 5.052 2026-09-05 rev " + ARCHIVES["verilator"][1]


def base():
    path = ROOT.parent/"apbscore/runtime.py"
    if sha256(path.read_bytes()).hexdigest() != "f58b5afc6639b1a6fbb9c455b563ebf68a946a0fb0a33e8c079b65bb3b088047":
        raise ValueError("Unexpected apbscore toolchain helper")
    spec = importlib.util.spec_from_file_location("gcc_and_z3",path)
    lib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    return lib


def archive(name, fetch=False):
    repo, commit, digest = ARCHIVES[name]
    path = CACHE/(name+".zip")
    if not path.is_file() and fetch:
        url = "https://codeload.github.com/"+repo+"/zip/"+commit
        with tempfile.TemporaryDirectory(dir=CACHE) as dest:
            part = Path(dest)/path.name
            subprocess.run(["curl.exe" if os.name=="nt" else "curl","--max-time","120","--retry","2",
                            "-fsSL","-o",str(part),url],timeout=400,check=True)
            if sha256(part.read_bytes()).hexdigest()!=digest:
                raise ValueError("ZIP checksum failed for "+url)
            part.replace(path)
    if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError("Missing or wrong "+name+" source. Run python labs/credit/runtime.py")
    return path


def allowed(name):
    return not (Path(name).is_absolute() or ".." in Path(name).parts or ":" in name or "\\" in name)


def unpack(name, target):
    with ZipFile(archive(name)) as bundle:
        if bundle.comment.decode()!=ARCHIVES[name][1]:
            raise ValueError("Unexpected source revision")
        for item in bundle.infolist():
            rel = item.filename.partition("/")[2]
            if item.is_dir() or rel.startswith(("test_regress/","examples/")):
                continue
            if item.external_attr>>28 not in (8,0) or not allowed(rel):
                raise ValueError(rel)
            path = target/rel
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(bundle.read(item))
            path.chmod(0o755 if item.external_attr>>16 & 0o111 else 0o644)


def build():
    with tempfile.TemporaryDirectory(prefix="credit-vl-",dir="/tmp") as tmp:
        work = Path(tmp)
        src = work/"vl"
        unpack("verilator",src)
        env = dict(HOME=tmp,PATH="/usr/bin:/bin",TMPDIR=tmp,LANG="C.UTF-8",PYTHONDONTWRITEBYTECODE="1",
                   VERILATOR_SRC_VERSION=ARCHIVES["verilator"][1])
        with (ROOT/".runs/build.log").open("w") as log:
            for cmd in [["autoconf"],["./configure","--disable-dependency-tracking","--enable-light-debug"],
                        ["make","-s","-C","src","-j6","../bin/verilator_bin","../bin/verilator_coverage_bin_dbg","VL_NOOPT=1"]]:
                print("$ "+" ".join(cmd),file=log,flush=True)
                subprocess.run(cmd,cwd=src,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1200)
            env["VERILATOR_ROOT"] = str(src)
            for app in ("verilator","verilator_coverage"):
                version = subprocess.check_output([str(src/"bin"/app),"--version"],env=env,cwd=src,text=True,timeout=20).strip()
                if version!=VERSION:
                    raise ValueError(version)
                print(version,file=log)
        with tempfile.TemporaryDirectory(dir=CACHE) as temp:
            path = Path(temp)/"vl052.tar"
            with tarfile.open(path,"w") as bundle:
                for name in ("bin","include"):
                    bundle.add(src/name,arcname=name)
            digest = sha256(path.read_bytes()).hexdigest()
            path.replace(CACHE/path.name)
            (CACHE/"vl052.sha256").write_text(digest+"\n")


def stage(work, log):
    env = base().stage(work,log)
    for name,(_,commit,digest) in ARCHIVES.items():
        archive(name)
        print("ZIP",name,commit,digest,file=log)
    path = CACHE/"vl052.tar"
    if not path.exists() or sha256(path.read_bytes()).hexdigest()!=(CACHE/"vl052.sha256").read_text().strip():
        raise ValueError("Run python labs/credit/runtime.py to build the local simulator")
    vl = work/"vl052"
    with tarfile.open(path,"r:") as bundle:
        for item in bundle:
            if not (item.isdir() or item.isfile()) or not allowed(item.name):
                raise ValueError(item.name)
            if item.isfile():
                dest = vl/item.name
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(bundle.extractfile(item).read())
                dest.chmod(0o755 if item.mode&0o111 else 0o644)
    unpack("uvm",work/"uvm")
    env.update(VERILATOR_ROOT=str(vl),VERILATOR=str(vl/"bin/verilator"),UVM_HOME=str(work/"uvm"),
               BUILD_ROOT=str(work/"build"),BUILD_JOBS="6",MAKEFLAGS="OPT_FAST=-O0 OPT_GLOBAL=-O0 OPT_SLOW=-O0",
               PATH=str(vl/"bin")+":"+env["PATH"])
    return env


def main():
    if "--build-only" not in sys.argv:
        CACHE.mkdir(exist_ok=True,parents=True)
        for _ in base().packages():
            pass
        for name in ARCHIVES:
            print("Verifying",name,flush=True)
            archive(name,True)
        if os.name=="nt":
            return subprocess.call(["wsl.exe","-d","Ubuntu-20.04","-e","/usr/bin/python3","-B","-s",
                                    "runtime.py","--build-only"],cwd=ROOT)
    print("Building private simulator. See .runs/build.log",flush=True)
    build()
    print("Verified", VERSION)
    return 0


if __name__=="__main__":
    sys.exit(main())
