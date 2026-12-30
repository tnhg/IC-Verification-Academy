"""Prepare only the local formal tools. No system installation."""
from hashlib import sha256
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
LABS=ROOT.parent
CACHE=ROOT/".runs/packages"
SBY_COMMIT="1b36b27d90c99f4bd8c732532ccd88e361d5b5d9"
PACKAGES={
    "sby.zip":(241056,"69f1f76173316ac9637b5c5e7c08e07381464310a7ad00223c0462afbe0953fb",
               ("https://codeload.github.com/YosysHQ/sby/zip/"+SBY_COMMIT,)),
    "click.whl":(98188,"63c132bbbed01578a06712a2d1f497bb62d9c1c0d329b7903a866228027263b2",
                 ("https://files.pythonhosted.org/packages/7e/d4/7ebdbd03970677812aac39c869717059dbb71a4cfc033ca6e5221787892c/click-8.1.8-py3-none-any.whl",)),
    "yices.tar.gz":(17499649,"10bf60dd8f96ac357aa168049697bed526a9bf5904906a8d79087ae150a4b2ef",
                     ("https://api.github.com/repos/SRI-CSL/yices2/releases/assets/760327604",
                      "https://github.com/SRI-CSL/yices2/releases/download/yices-2.8.0/yices-2.8.0-x86_64-pc-linux-gnu-static-gmp.tar.gz"))
}
VERSIONS={
    "sby --version":"SBY v0.52",
    "yosys -V":"Yosys 0.52 (git sha1 fee39a3284c90249e1d9684cf6944ffbbcbb8f90)",
    "yices-smt2 --version":"Yices 2.8.0",
    "python3 --version":"Python 3.11.13",
    "iverilog -V":"Icarus Verilog version 12.0 (stable) ()",
    "vvp -V":"Icarus Verilog runtime version 12.0 (stable) ()",
}


def verify(path, size, digest):
    return path.is_file() and path.stat().st_size==size and sha256(path.read_bytes()).hexdigest()==digest


def packages(fetch=False):
    if fetch:
        CACHE.mkdir(parents=True,exist_ok=True)
    for name,(size,digest,urls) in PACKAGES.items():
        path=CACHE/name
        if fetch and not path.exists():
            with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
                part=Path(tmp)/name
                for url in urls:
                    cmd=["curl.exe" if os.name=="nt" else "curl","-sSfL","--max-time","120",
                         "--retry","1","--max-filesize",str(size),"-H","Accept: application/octet-stream",
                         "-o",str(part),url]
                    if subprocess.run(cmd,timeout=260).returncode==0 and verify(part,size,digest):
                        part.replace(path)
                        break
        if not verify(path,size,digest):
            raise ValueError("Missing or wrong "+name+". Run python labs/mesi/runtime.py")
        yield name,digest


def stage(work,log):
    env=dict(HOME=str(work),TMPDIR=str(work),LANG="C.UTF-8",PYTHONNOUSERSITE="1",
             PYTHONDONTWRITEBYTECODE="1",PYTHONUNBUFFERED="1")
    target=work/"bin"
    target.mkdir()
    env["PATH"]=str(target)+":/usr/bin:/bin"
    for name,digest in packages():
        print("VERIFIED",name,digest,file=log)
    helper=LABS/"apbtimer/extras.py"
    for path,digest in [(helper,"b5e3bd3166a7f14aacae95c0ff682d60a7cf49f2194225d2f40457851ca57231"),
                        (helper.with_name("packages.json"),"f8f8698e5efe6b86097bdcc598cd4ea068a8cadefeb353d6ab998531f381b763")]:
        if sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("Unexpected Yosys helper "+str(path))
    spec=importlib.util.spec_from_file_location("private_yosys",helper)
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    lib.extract(work,env,log)
    def install(name,body):
        f=target/name
        f.write_text("#!/bin/sh\n"+body+"\n")
        f.chmod(0o755)
    env["PY311"]=str(LABS/"newrtl/.runtime/python/bin/python3")
    env["IV_HOME"]=str(LABS/"newrtl/.runtime/icarus")
    env["PYTHONPATH"]=env["YROOT"]+"/share/yosys:"+str(work/"click.whl")
    (work/"click.whl").write_bytes((CACHE/"click.whl").read_bytes())
    install("python3",'exec "$PY311" -B -s "$@"')
    for name,opt in (("iverilog","-B"),("vvp","-M")):
        install(name,f'export LD_LIBRARY_PATH="$IV_HOME/lib"\nexec "$IV_HOME/bin/{name}" {opt} "$IV_HOME/lib/ivl" "$@"')
    for name in ("yosys-smtbmc","yosys-witness"):
        install(name,f'exec "$PY311" -B -s "$YROOT/bin/{name}" "$@"')
    build=work/"sby"
    build.mkdir()
    with ZipFile(CACHE/"sby.zip") as bundle:
        if bundle.comment.decode()!=SBY_COMMIT:
            raise ValueError("Unexpected SymbiYosys commit")
        for name in bundle.namelist():
            rel=name.split("/",1)[1]
            if rel in ("Makefile",".gittag") or re.fullmatch(r"sbysrc/sby\w*\.py",rel):
                path=build/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(bundle.read(name))
    subprocess.run(["make","-s","install","PREFIX="+str(work)],env=env,cwd=build,timeout=30,
                   stdout=log,stderr=subprocess.STDOUT,check=True)
    with tarfile.open(CACHE/"yices.tar.gz") as bundle:
        solver=target/"yices-smt2"
        solver.write_bytes(bundle.extractfile("yices-2.8.0/bin/yices-smt2").read())
        solver.chmod(0o755)
    for command,version in VERSIONS.items():
        info=subprocess.check_output(command.split(),env=env,cwd=work,timeout=20,
                                     stderr=subprocess.STDOUT,text=True)
        if info.splitlines()[0]!=version or "Unable to" in info:
            raise ValueError(info[:160])
        print(version,file=log,flush=True)
    return env


if __name__=="__main__":
    for name,digest in packages(fetch=True):
        print("VERIFIED",name,digest,flush=True)
