"""Fixed invocation of the local XSim toolchain. Never accepts paths or commands from the learner."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
CMDS = (("xvlog","-sv","-L","uvm","work.sv"),
        ("xelab","-timescale","1ns/1ps","-mt","4","-L","uvm","classroom","-s","sim"),
        ("xsim","sim","-sv_seed","1","-runall"))
TOOL = "XSim 2023.2 · UVM 1.2"


def digest(source):
    return hashlib.sha256(source.encode("ascii")).hexdigest()


def simulate(name, source):
    work = HERE / ".runs"
    work.mkdir(exist_ok=True)
    log = f"LAB {name} SHA256 {digest(source)}\n"
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    with TemporaryDirectory(prefix="compile-", dir=work) as temp:
        here = Path(temp)
        (here/"work.sv").write_bytes(source.encode("ascii"))
        for command in CMDS:
            binary = shutil.which(command[0])
            if not binary:
                raise RuntimeError("请确认 Vivado 2023.2 的 bin 目录已加入 PATH，未找到 "+command[0]+"。")
            proc = subprocess.run([binary,*command[1:]], cwd=here, stdin=subprocess.DEVNULL,
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
            text = proc.stdout.decode("utf8","backslashreplace").replace("\r","")
            for prefix in (str(here), here.as_posix()):
                text = text.replace(prefix+"/","").replace(prefix+"\\","")
            text = re.sub(r'(?m)^(UVM_\w+) \S*:.*?[/\\]xlnx_uvm_package\.sv\(',
                          r'\1 <uvm>/xlnx_uvm_package.sv(',text)
            text = re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]xlnx_uvm_package\.sv',
                          "<uvm>/xlnx_uvm_package.sv",text)
            text = re.sub(r"(?m)^Running: .+?[/\\]xelab\.exe ", "Running: xelab ", text)
            log += "$ "+" ".join(command)+"\n"+text.rstrip()+f"\nEXIT {proc.returncode}\n"
            if proc.returncode:
                raise RuntimeError(command[0]+" 未正常结束。\n"+text[-1200:])
    return log, datetime.now(timezone.utc).isoformat(timespec="seconds")
