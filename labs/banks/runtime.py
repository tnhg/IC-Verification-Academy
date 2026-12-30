"""Private verified dependencies for the upstream pyuvm simulations and SBY."""
from hashlib import sha256
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec
import json
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
LABS = ROOT.parent
CACHE = ROOT/".runs/wheels"
LZ4 = (74880, "55ad08848277e795ed25cdc50ec9a543492ac9b39375b37be57af1aec5b6843a",
       "https://archive.ubuntu.com/ubuntu/pool/main/l/lz4/liblz4-dev_1.9.2-2ubuntu0.20.04.1_amd64.deb")
YOSYS = (3246556, "00cb3419d9c2e8964e588cbfa8a46b8d0ff4b391083a53a82d49ec1c2766330b",
         "https://deb.debian.org/debian/pool/main/y/yosys/yosys_0.23-6_amd64.deb")


def checked(path,digest):
    if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError("Missing or changed file "+str(path))
    return str(path.resolve())


def helper(name):
    path=LABS/name/"runtime.py"
    checked(path,{"credit":"fc9a8fa89798868f38dbdeda085b50a13e8548584aeb13ecb9df03205c7879f1",
                  "mesi":"981490e77e3a5b646c5daf9a3b704c3f8b0d0d22e9dceedd7f5ff8dcc520cc4d"}[name])
    spec=spec_from_file_location(name+"_tools",path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def packages():
    return json.loads(Path(checked(ROOT/"packages.json",
             "8cb97f472d2a3ac80cf933fabb555895b2d117ce5af8008a9b42b1bef7e934ab")).read_bytes())


def plots():
    return json.loads(Path(checked(ROOT/"plot.json",
             "c4fcc299726190eb8a214d7b6727686d79cccf429f0769014eb968c894f9b7fa")).read_bytes())


def prepare():
    CACHE.mkdir(exist_ok=True,parents=True)
    for name,(size,digest,url) in {**packages(),**plots(),"yosys23.deb":YOSYS,"lz4.deb":LZ4}.items():
        path=CACHE/name
        if not path.is_file():
            with tempfile.TemporaryDirectory(dir=CACHE) as temp:
                part=Path(temp)/name
                subprocess.run(["curl.exe" if os.name=="nt" else "curl","-sSfL","--max-time","150",
                             "--retry","2","--max-filesize",str(size),"-o",str(part),url],
                             timeout=470,check=True)
                checked(part,digest)
                part.replace(path)
        checked(path,digest)
        print("VERIFIED",name,digest,flush=True)


def stage(work,log,full=False):
    env=helper("credit").stage(work,log)
    base=LABS/"newrtl/.cache"
    py=checked(base/"py311.tar.gz","511ceceeff184ad742a35583755f5070c0274cc0f0bb5c9218abd939240a2146")
    subprocess.run(["tar","-xzf",py,"--no-same-owner"],cwd=work,env=env,check=True,timeout=90)
    files=[checked(CACHE/n,k[1]) for n,k in packages().items()]
    if full:
        files.extend(checked(CACHE/n,k[1]) for n,k in plots().items())
        path=checked(CACHE/"lz4.deb",LZ4[1])
        print("DEB liblz4-dev",LZ4[1],file=log,flush=True)
        subprocess.run(["dpkg-deb","-x",path,"lz4"],cwd=work,env=env,check=True,timeout=60)
        env.update(CPLUS_INCLUDE_PATH=str(work/"lz4/usr/include"),
                   LIBRARY_PATH=str(work/"lz4/usr/lib/x86_64-linux-gnu"),OPENBLAS_NUM_THREADS="1")
    files.append(checked(next(base.glob("find_libpython-*.whl")),
                         "7690dcf6442cdce39c0df191903fd5ecf9af437fa920effb6569fbf2c8ca8ab4"))
    env.update(PATH=str(work/"python/bin")+":"+env["PATH"],PYTHONNOUSERSITE="1",PYTHONUNBUFFERED="1",
               PIP_NO_CACHE_DIR="1",PIP_DISABLE_PIP_VERSION_CHECK="1",PIP_NO_INDEX="1")
    subprocess.run(["python3","-B","-s","-m","pip","install","--no-deps","--no-index",*files],
                   cwd=work,env=env,timeout=120,stdout=log,stderr=subprocess.STDOUT,check=True)
    return env


def formal(work,env,log):
    here=work/"formal-tools"
    here.mkdir()
    prove=helper("mesi").stage(here,log)
    prove.update(WD=env["WD"])
    (here/"bin/z3").symlink_to(work/"bin/z3")
    (here/"bin/yosys-abc").symlink_to(Path(prove["YLIB"])/"yosys-abc")
    # Yosys 0.52 parses the commas in the unmodified synthesis script as
    # separate commands. Use the 0.23 parser and the same ABC and loader.
    package=checked(CACHE/"yosys23.deb",YOSYS[1])
    print("DEB yosys23",YOSYS[1],file=log,flush=True)
    subprocess.run(["dpkg-deb","-x",package,"bookworm"],cwd=work,env=prove,check=True,timeout=60)
    root=work/"bookworm/usr"
    dll=root/"lib/loader"
    dll.mkdir(parents=True)
    (root/"lib/share").symlink_to(root/"share")
    for name in ("ld-linux-x86-64.so.2","yosys-abc"):
        shutil.copyfile(Path(prove["YLIB"])/name,dll/name)
        (dll/name).chmod(0o755)
    (root/"bin/berkeley-abc").symlink_to(dll/"yosys-abc")
    exe=root/"bin/yosys23"
    script=root/"bin/yosys"
    script.rename(exe)
    script.write_text('#!/bin/sh\nexec "'+str(dll)+'/ld-linux-x86-64.so.2" --library-path "$YLIB" "'+str(exe)+'" "$@"\n')
    script.chmod(0o755)
    return prove,dict(prove,PATH=str(script.parent)+":"+prove["PATH"])


if __name__=="__main__":
    prepare()
