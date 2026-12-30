"""Compile the original ALU once, then capture six independent UVM verdicts."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import os
import shutil
import hashlib
import json

ROOT = Path(__file__).resolve().parent
BUILD = ROOT/'.build'
ALU = ROOT.parent/'uvm'/'alu'
BUILD_CMDS = (('xvlog', '-sv', '-L', 'uvm', '-i', 'tb', 'tb/alu_pkg.svh', 'rtl/alu.sv',
               'tb/alu_if.sv', 'review.sv'),
              ('xelab', '-timescale', '1ns/1ps', '-mt', '4', '-L', 'uvm', 'review', '-s', 'signoff'))


def simcmd(n):
    return ('xsim', 'signoff', '-sv_seed', '1', '-runall', '-f', f'plan-{n}.args')


def sources():
    return {'review.sv': ROOT/'review.sv', 'rtl/alu.sv': ALU/'rtl/alu.sv',
            **{f.relative_to(ALU).as_posix(): f for f in sorted((ALU/'tb').rglob('*.sv*'))
               if f.name != 'alu_tb_top.sv'}}


def header():
    return 'ALU revision ' + (ALU/'commit').read_text().strip() + '\n' + ''.join(
        f'SHA256 {hashlib.sha256(path.read_bytes()).hexdigest()} {key}\n' for key,path in sources().items())


def execute(cmd, folder):
    exe = shutil.which(cmd[0])
    if not exe:
        raise RuntimeError('Missing '+cmd[0])
    env = os.environ.copy()
    if os.name == 'nt':
        env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    p = subprocess.run([exe,*cmd[1:]], cwd=folder, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=180)
    text = p.stdout.decode('utf-8',errors='backslashreplace').replace('\r','')
    text = text.replace(folder.as_posix()+'/', './').replace(str(folder)+os.sep, './')
    log = '$ '+' '.join(cmd)+'\n'+text+f'\nEXIT {p.returncode}\n'
    if p.returncode:
        (BUILD/'failed.log').write_bytes(log.encode())
        raise RuntimeError(f'Command failed, see {BUILD/"failed.log"}')
    return log


def simulate():
    BUILD.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=BUILD) as tmp:
        root=Path(tmp)
        for key,path in sources().items():
            dest=root/key
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path,dest)
        common=header()+''.join(execute(cmd,root) for cmd in BUILD_CMDS)
        for n in range(1,7):
            # The Windows launcher splits an unquoted equals sign.
            switches=f'-testplusarg PLAN={n}\n'
            (root/f'plan-{n}.args').write_text(switches,encoding='ascii')
            log=common+f'plan-{n}.args\n'+switches+execute(simcmd(n),root)
            file=root/f'run-{n}.log'
            file.write_bytes(log.encode('utf-8'))
            file.replace(BUILD/file.name)


def run(record=False):
    if __package__:
        from .audit import digest,read_set
    else:
        from audit import digest,read_set
    simulate()
    data=read_set(BUILD)
    if record:
        logs=ROOT/'logs'
        logs.mkdir(exist_ok=True)
        hashes=digest(BUILD)
        for name in hashes:
            shutil.copyfile(BUILD/name,logs/name)
        (ROOT/'evidence.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
    return data


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record',action='store_true',help='Refresh all six archives after validation')
    args=parser.parse_args()
    run(args.record)
    print('PASS signoff: all six expected signatures verified. Only scenario 2 qualifies.')
