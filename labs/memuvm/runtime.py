"""Verify private UVM and ripgrep files. Use the local credit simulator build."""
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
LABS=ROOT.parent
CACHE=ROOT/".runs/packages"
REV="5d72b6618acfddece7f09382a032ccbc05862fdc"
TOOLS={
    "chip.zip":(1093950,"6ee3cd6bdd7f2358a6c8e25567012ecbfc13fd565115055f09c868d3ede13c30",
                "https://codeload.github.com/chipsalliance/uvm-verilator/zip/"+REV),
    "rg.deb":(1172872,"1da00443e45cae85e9597ec3ca96d194ae6a5d575457e33271eabca147a5739b",
              "https://archive.ubuntu.com/ubuntu/pool/universe/r/rust-ripgrep/ripgrep_11.0.2-1ubuntu0.1_amd64.deb"),
}
VERSIONS={
    "rg --version":"ripgrep 11.0.2",
    "verilator --version":"Verilator 5.052 2026-09-05 rev ea338be98e1e838d3518809ce8899f85a009963c",
    "g++ --version":"x86_64-linux-gnu-g++-10 (Ubuntu 10.5.0-1ubuntu1~20.04) 10.5.0",
    "iverilog -V":"Icarus Verilog version 12.0 (stable) ()",
    "vvp -V":"Icarus Verilog runtime version 12.0 (stable) ()",
}


def valid(path,size,digest):
    return path.is_file() and path.stat().st_size==size and sha256(path.read_bytes()).hexdigest()==digest


def packages(fetch=False):
    if fetch:
        CACHE.mkdir(parents=True,exist_ok=True)
    for name,(size,digest,url) in TOOLS.items():
        path=CACHE/name
        if fetch and not path.exists():
            with tempfile.TemporaryDirectory(dir=CACHE) as d:
                tmp=Path(d)/name
                subprocess.run(["curl.exe" if os.name=="nt" else "curl","-fsSL","--max-time","120",
                                "--retry","2","--max-filesize",str(size),"-o",str(tmp),url],check=True,timeout=390)
                if valid(tmp,size,digest):
                    tmp.replace(path)
        if not valid(path,size,digest):
            raise ValueError("Missing or wrong "+name+". Run python labs/memuvm/runtime.py")
        yield name,digest


def stage(work,log):
    helper=LABS/"credit/runtime.py"
    if sha256(helper.read_bytes()).hexdigest()!="fc9a8fa89798868f38dbdeda085b50a13e8548584aeb13ecb9df03205c7879f1":
        raise ValueError("Unexpected credit helper")
    spec=importlib.util.spec_from_file_location("credit_tools",helper)
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    env=lib.stage(work,log)
    for name,digest in packages():
        print("VERIFIED",name,digest,file=log)
    # Point the original build to its own pinned UVM instead of credit's copy.
    chip=work/"chip"
    with ZipFile(CACHE/"chip.zip") as z:
        if z.comment.decode()!=REV:
            raise ValueError("Unexpected CHIPS Alliance UVM commit")
        for item in z.infolist():
            prefix,_,rel=item.filename.partition("/")
            if item.is_dir():
                continue
            if prefix!="uvm-verilator-"+REV or not lib.allowed(rel) or item.external_attr>>28 not in (8,0):
                raise ValueError(item.filename)
            target=chip/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(z.read(item))
    subprocess.run(["dpkg-deb","-x",str(CACHE/"rg.deb"),"rg"],cwd=work,env=env,check=True,
                   timeout=30,stdout=log,stderr=subprocess.STDOUT)
    env.update(UVM_HOME=str(chip),JOBS="4",PATH=str(work/"rg/usr/bin")+":"+env["PATH"],
               IV_HOME=str(LABS/"newrtl/.runtime/icarus"),PYTHONNOUSERSITE="1")
    for tool,flag in (("iverilog","-B"),("vvp","-M")):
        path=work/"bin"/tool
        path.write_text('#!/bin/sh\nexport LD_LIBRARY_PATH="$IV_HOME/lib"\n'
                        f'exec "$IV_HOME/bin/{tool}" {flag} "$IV_HOME/lib/ivl" "$@"\n')
        path.chmod(0o755)
    print("UVM_HOME CHIPS Alliance "+REV,file=log)
    for command,version in VERSIONS.items():
        result=subprocess.check_output(command.split(),cwd=work,env=env,timeout=20,
                                       stderr=subprocess.STDOUT,text=True)
        if result.splitlines()[0]!=version or "Unable to" in result:
            raise ValueError(result[:160])
        print(version,file=log,flush=True)
    return env


if __name__=="__main__":
    for pkg,digest in packages(True):
        print("VERIFIED",pkg,digest,flush=True)
