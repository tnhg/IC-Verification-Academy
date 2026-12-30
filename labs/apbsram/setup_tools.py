"""Validate the complete upstream Git tree before placing it in a temporary workspace."""
from pathlib import Path
from hashlib import sha1,sha256
import json
import shutil
import re
import subprocess
import os

ROOT=Path(__file__).resolve().parent
META=json.loads((ROOT/"source.json").read_bytes())
VENDOR=ROOT/"vendor/apbsram"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
RTL=("rtl/apb_regs.sv","rtl/apb_top.sv","rtl/sram_ctrl.sv")
MUTANT="X_read_op_writes_memory"
MUT_SHA="7c3de2b7509891f6976ffefa6f493c769070411457d42e73fa4db65b6a45d3f2"
PROBE="413864da7c4431154f9724c362523de93b52a70ae66fa614cfeb20dac5cccf6f"
ORIGIN=f"{META['repo']} @ {META['commit']}"


def check(ok,why):
    if not ok:raise ValueError(why)


def digest(data):
    return sha256(data).hexdigest()


def git_obj(kind,data):
    return sha1(kind+b" %d\0"%len(data)+data).digest()


def tree(rows):
    entries={}
    folders={}
    for p,mode,blob in rows:
        key,_,rem=p.partition("/")
        if rem:
            folders.setdefault(key,[]).append((rem,mode,blob))
        else:
            entries[key]=mode.encode()+b" "+key.encode()+b"\0"+blob
    for key,children in folders.items():
        entries[key+"/"]=b"40000 "+key.encode()+b"\0"+tree(children)
    return git_obj(b"tree",b"".join(entries[k] for k in sorted(entries)))


def sources():
    check(digest((ROOT/"source.json").read_bytes())=="6009d8b2afdc7bf9b9c40b56d10a90a4247c0c1f961de5881c8f6a3ab4849cc3","Manifest changed")
    check(digest((ROOT/"probe.sv").read_bytes())==PROBE,"Probe changed")
    info={f["path"]:f for f in META["files"]}
    check(len(info)==12 and not META["fork"] and META["license"]=="MIT","Unexpected metadata")
    files={}
    for p in VENDOR.rglob("*"):
        check(not p.is_symlink() and VENDOR in p.resolve().parents,"Unexpected source path")
        if p.is_file():files[p.relative_to(VENDOR).as_posix()]=p.read_bytes()
    check(files.keys()==info.keys(),"Source file list")
    rows=[]
    for name,data in files.items():
        f=info[name]
        check(digest(data)==f["sha256"] and len(data)==f["size"],"Content "+name)
        blob=git_obj(b"blob",data)
        check(blob.hex()==f["sha"] and f["mode"] in ("100644","100755"),"Blob "+name)
        rows.append((name,f["mode"],blob))
    check(tree(rows).hex()==META["tree"],"Root tree")
    check(b"MIT License" in files["LICENSE"] and b"2026 Avani Kumar" in files["LICENSE"],"MIT notice")
    return files


def stage(work,fault=False):
    files=sources()
    if fault:
        name="rtl/sram_ctrl.sv"
        before=b"if (done && wr) mem[addr] <= wdata;"
        check(files[name].count(before)==1 and before in files[name].splitlines()[22],"Ambiguous mutation")
        files[name]=files[name].replace(before,b"if (done) mem[addr] <= wdata;")
        check(digest(files[name])==MUT_SHA,"Unexpected mutant")
    repo=work/"origin"
    for path,data in files.items():
        dest=repo/path
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(data)
    (repo/"sim").mkdir()
    return repo


def labs():
    return next(p/"labs" for p in ROOT.parents if (p/"labs/newrtl").is_dir())


def shell(work):
    # Use cached Icarus only. The module copy and the wrappers are private.
    iv=labs()/"newrtl/.runtime/icarus"
    check((iv/"bin/iverilog").is_file(),"Prepare the cached simulator with labs/newrtl/setup.sh")
    tools=work/"bin";tools.mkdir()
    ivl=work/"ivl"
    shutil.copytree(iv/"lib/ivl",ivl)
    for conf in (ivl/"vvp.conf",ivl/"vvp-s.conf"):
        txt,n=re.subn(r"(?m)^flag:VVP_EXECUTABLE=.*$","flag:VVP_EXECUTABLE="+str(tools/"vvp"),conf.read_text())
        check(n==1,"Icarus interpreter relocation")
        conf.write_text(txt)
    for name,opt in [("iverilog","-B"),("vvp","-M")]:
        binary=tools/name
        binary.write_text(f'#!/bin/sh\nexec "$IVROOT/bin/{name}" {opt} "$IVL" "$@"\n')
        binary.chmod(0o755)
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",IVROOT=str(iv),IVL=str(ivl),
             LD_LIBRARY_PATH=str(iv/"lib"),LANG="C.UTF-8",TERM="dumb",PYTHONDONTWRITEBYTECODE="1",
             PYTHONNOUSERSITE="1",PYTHONUNBUFFERED="1",PYTHONHASHSEED="0")
    for name,want in (("iverilog",IV),("vvp",VVP)):
        txt=subprocess.check_output([name,"-V"],cwd=work,env=env,stderr=subprocess.STDOUT,text=True,timeout=15)
        check(txt.splitlines()[0]==want,"Unexpected "+name)
    return env
