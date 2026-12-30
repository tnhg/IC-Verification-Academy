"""Validate the complete upstream Git tree before placing it in a temporary workspace."""
from pathlib import Path
from hashlib import sha1,sha256
import json
import shutil
import re
import subprocess
import importlib.util

ROOT=Path(__file__).resolve().parent
META=json.loads((ROOT/"source.json").read_bytes())
VENDOR=ROOT/"vendor/fir4"
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
RTL="rtl/fir4_pipeline.v"
MUTANT="history_while_blocked"
MUT_SHA="3f154e9923500b9e62ba391d4dba35802b868f0ade7e6bbbe66d1104fb70ca85"
PROBE="e1b8fb6a2fbcca31b0e940f30d18c8bd78a35de2478a5a88d1b6862e35c12077"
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
    check(digest((ROOT/"source.json").read_bytes())=="861774a0699af71f1dcad8a1e84b5964d640afb82d82e62ed3ede6d0e25b6f41","Manifest changed")
    check(digest((ROOT/"probe.sv").read_bytes())==PROBE,"Probe changed")
    info={f["path"]:f for f in META["files"]}
    check(len(info)==64 and not META["fork"] and META["license"]=="MIT","Unexpected metadata")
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
    check(b"MIT License" in files["LICENSE"] and b"2026 Albin Cleatus" in files["LICENSE"],"MIT notice")
    return files



def mutate(data):
    before=b"""            if(r1) begin"""
    after=b"""            if(!r1 && in_valid) begin
                z3<=z2; z2<=z1; z1<=in_sample;
            end
            if(r1) begin"""
    check(data.count(before)==1,"Mutation target")
    result=data.replace(before,after)
    check(digest(result)==MUT_SHA,"Mutant identity")
    return result


def stage(work,fault=False):
    files=sources()
    if fault:
        files[RTL]=mutate(files[RTL])
    repo=work/"origin"
    for row in META["files"]:
        name=row["path"]
        dest=repo/name
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(files[name])
        dest.chmod(int(row["mode"][-3:],8))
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
        binary.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH="$IVROOT/lib"\nexec "$IVROOT/bin/{name}" {opt} "$IVL" "$@"\n')
        binary.chmod(0o755)
    env=dict(HOME=str(work),TMPDIR=str(work),PATH=f"{tools}:/usr/bin:/bin",IVROOT=str(iv),IVL=str(ivl),
             LANG="C.UTF-8",TERM="dumb",PYTHONDONTWRITEBYTECODE="1",
             PYTHONNOUSERSITE="1",PYTHONUNBUFFERED="1",PYTHONHASHSEED="0")
    for name,want in (("iverilog",IV),("vvp",VVP)):
        txt=subprocess.check_output([name,"-V"],cwd=work,env=env,stderr=subprocess.STDOUT,text=True,timeout=15)
        check(txt.splitlines()[0]==want,"Unexpected "+name)
    py=labs()/"newrtl/.runtime/python/bin/python3"
    env["PY311"]=str(py)
    binary=tools/"python3"
    binary.write_text('#!/bin/sh\nexec "$PY311" -B -s "$@"\n')
    binary.chmod(0o755)
    version=subprocess.check_output(["python3","--version"],cwd=work,env=env,timeout=15,text=True)
    check(version.strip()=="Python 3.11.13","Unexpected Python")
    return env


def yosys(work,env,log):
    helper=labs()/"apbtimer/extras.py"
    check(digest(helper.read_bytes())=="b5e3bd3166a7f14aacae95c0ff682d60a7cf49f2194225d2f40457851ca57231","Yosys helper")
    check(digest(helper.with_name("packages.json").read_bytes())=="f8f8698e5efe6b86097bdcc598cd4ea068a8cadefeb353d6ab998531f381b763","Yosys packages")
    spec=importlib.util.spec_from_file_location("private_yosys",helper)
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    lib.extract(work,env,log)
    version=subprocess.check_output(["yosys","-V"],cwd=work,env=env,text=True,timeout=15)
    check(version.strip()=="Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)","Yosys version")
    print(version.strip(),file=log,flush=True)
