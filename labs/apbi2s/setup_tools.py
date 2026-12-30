"""Stage pinned source and privately relocate the cached Icarus VVP interpreter."""
from hashlib import sha1,sha256
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path(__file__).resolve().parent
VENDOR=ROOT/"vendor/apbi2s"
RTL="apb_i2s/rtl/verilog/apb_i2s.v"
SIM="apb_i2s/sim/rtl_sim/run"
META=json.loads((ROOT/"source.json").read_bytes())
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
PYTHON="Python 3.8.10"
PROBE="7ad8fc78013cac9c9bec444828fa41511d9bfe5ce7727be4b11d5f377c0caa8d"

def check(value,context):
    if not value:
        raise ValueError(context)

def sha(data):
    return sha256(data).hexdigest()

def sources():
    check(sha((ROOT/"source.json").read_bytes())=="f10399a9fee143bb30b6485b228fbdb130114e55bb1555f974001fe49bdd822f","Source manifest changed")
    files={}
    for f in VENDOR.rglob("*"):
        check(not f.is_symlink() and VENDOR in f.resolve().parents,"Invalid source path")
        if f.is_file():
            files[f.relative_to(VENDOR).as_posix()]=f.read_bytes()
    check(len(files)==70 and {p:sha(b) for p,b in files.items()}==META["files"],"Pinned simulation sources changed")
    check({p:sha1(b"blob %d\0"%len(b)+b).hexdigest() for p,b in files.items()}==META["blob"],"Git tree mismatch")
    check(b"BSD 3-Clause License" in files["LICENSE"] and b"2026, arvern-dev" in files["LICENSE"],"BSD notice")
    for p in rtl():
        check(b"SPDX-License-Identifier: BSD-3-Clause" in files[p],"RTL license "+p)
    check(sha((ROOT/"probe.sv").read_bytes())==PROBE,"Probe changed")
    return files

def rtl():
    paths=sorted(p for p in META["files"] if "/rtl/verilog/" in p and p.endswith(".v"))
    check(len(paths)==11 and len({Path(p).name for p in paths})==11,"RTL file count")
    return paths

def mutation(raw):
    old=b"assign irq_sticky_nxt = irq_set | (irq_sticky & ~irq_w1c);"
    new=b"assign irq_sticky_nxt = (irq_set | irq_sticky) & ~irq_w1c;"
    check(raw.count(old)==1 and raw.splitlines()[584]==old,"Unexpected IRQ equation")
    changed=raw.replace(old,new)
    return changed,"MUTANT CLEAR_WINS "+RTL+":585 sha256="+sha(changed)

def stage(work,fault=False):
    for rel,raw in sorted(sources().items()):
        if fault and rel==RTL:
            raw=mutation(raw)[0]
        dest=work/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
        dest.chmod(0o755 if rel in META["executable"] else 0o644)
    (work/"probe.sv").write_bytes((ROOT/"probe.sv").read_bytes())

def labs():
    for parent in ROOT.parents:
        if (parent/"labs/newrtl").is_dir():
            return parent/"labs"
    raise FileNotFoundError("labs/newrtl not found")

def icarus(work):
    iv=labs()/"newrtl/.runtime/icarus"
    check((iv/"bin/iverilog").is_file(),"Prepare the local Icarus tools with labs/newrtl/setup.sh")
    tools=work/"bin";tools.mkdir()
    ivl=work/"ivl"
    # The cached build contains a build-host placeholder. The native scripts
    # run ./simv directly, so resolve its interpreter inside this scratch copy.
    shutil.copytree(iv/"lib/ivl",ivl)
    for conf in (ivl/"vvp.conf",ivl/"vvp-s.conf"):
        source,n=re.subn(r"(?m)^flag:VVP_EXECUTABLE=.*$","flag:VVP_EXECUTABLE="+str(tools/"vvp"),conf.read_text())
        check(n==1,"Icarus interpreter relocation")
        conf.write_text(source)
    for name,opt in (("iverilog","-B"),("vvp","-M")):
        exe=tools/name
        exe.write_text(f'#!/bin/sh\nexec "$IVROOT/bin/{name}" {opt} "$IVL" "$@"\n')
        exe.chmod(0o755)
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",
             IVROOT=str(iv),IVL=str(ivl),LD_LIBRARY_PATH=str(iv/"lib"),
             LANG="C.UTF-8",TERM="dumb",PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1",
             PYTHONUNBUFFERED="1",PYTHONHASHSEED="0")
    for cmd,want in ((["iverilog","-V"],IV),(["vvp","-V"],VVP)):
        raw=subprocess.check_output(cmd,cwd=work,env=env,stderr=subprocess.STDOUT,text=True,timeout=15)
        check(raw.splitlines()[0]==want,"Unexpected tool "+cmd[0])
    return env
