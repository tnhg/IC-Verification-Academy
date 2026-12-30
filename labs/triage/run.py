"""Reproduce teaching fixtures in isolated XSim directories. Not an upstream project gate."""
import argparse
from collections import defaultdict
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile

from audit import ALL, ROOT, audit, check, program


def call(cmd,wd):
    exe = shutil.which(cmd[0])
    if not exe:
        raise RuntimeError(f"{cmd[0]} not found on PATH. Use the Vivado command shell.")
    env = os.environ.copy()
    if os.name=="nt":
        env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
    p = subprocess.run([exe,*cmd[1:]],cwd=wd,env=env,timeout=150,stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    body = p.stdout.decode("utf8","backslashreplace").replace("\r","")
    body = body.replace(wd.as_posix()+"/","").replace(str(wd)+os.sep,"")
    body = re.sub(r"(?m)^Running: .*?[/\\]xelab\.exe ", "Running: xelab ",body)
    return p.returncode,"$ "+" ".join(cmd)+"\n"+body.rstrip()+f"\nEXIT {p.returncode}\n"


def execute(names,out):
    # Reuse identical compiled sources, always starting a fresh xsim process per trial.
    groups = defaultdict(list)
    for name in names:
        groups[program(name)[3]].append(name)
    for head,subset in groups.items():
        files,commands,_,_ = program(subset[0])
        with tempfile.TemporaryDirectory(prefix="trial-",dir=out) as folder:
            wd = Path(folder)
            (wd/"src").mkdir()
            for file,data in files.items():
                (wd/file).write_bytes(data)
            common = head
            for cmd in commands[:2]:
                code,part = call(cmd,wd)
                common += part
                if code!=0 and subset[0]!="gate-build":
                    (out/"build-error.log").write_bytes(common.encode())
                    raise RuntimeError("See .runs/build-error.log")
            for name in subset:
                text = common
                if name!="gate-build":
                    _,cmds,args,_ = program(name)
                    if args:
                        (wd/"trial.args").write_bytes(args.encode("ascii"))
                        text += "trial.args\n"+args
                    _,result = call(cmds[-1],wd)
                    text += result
                path = out/(name+".log")
                path.write_bytes(text.encode("utf8"))
                check(name,text)
                print("Verified expected classroom outcome:",name,flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case",nargs="?",choices=ALL)
    cli.add_argument("--record",action="store_true",help="replace archive after all outcomes are verified")
    args = cli.parse_args()
    if args.case and args.record:
        cli.error("refresh only the complete archive")
    names = (args.case,) if args.case else ALL
    out = ROOT/".runs"
    out.mkdir(exist_ok=True)
    execute(names,out)
    if not args.case:
        audit(out)
    if args.record:
        archive = ROOT/"logs"
        archive.mkdir(exist_ok=True)
        for name in names:
            file = name+".log"
            shutil.copyfile(out/file,archive/file)
        audit()


if __name__=="__main__":
    main()
