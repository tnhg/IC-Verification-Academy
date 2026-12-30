"""Standalone diagnostic for %0t with and without $timeformat, no service or imports."""
from pathlib import Path
import subprocess
import hashlib
import tempfile
import shutil
import os
import sys
import re

HERE=Path(__file__).resolve().parent
SRC=HERE/'format-probe.sv'
COMMANDS=[('xvlog','-sv','exercise.sv'),
          ('xelab','-timescale','1ns/1ps','-mt','off','experiment','-s','sim'),
          ('xsim','sim','-sv_seed','1','-runall')]


def simulate():
    raw=SRC.read_bytes()
    out=[f'SHA256 {hashlib.sha256(raw).hexdigest()} {SRC.name}']
    env=dict(os.environ)
    if os.name=='nt':
        env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        (Path(tmp)/'exercise.sv').write_bytes(raw)
        for cmd in COMMANDS:
            out.append('\n$ '+' '.join(cmd))
            path=shutil.which(cmd[0])
            if not path:
                raise RuntimeError('Tool unavailable: '+cmd[0])
            proc=subprocess.run([path,*cmd[1:]],env=env,cwd=tmp,timeout=90,stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            out.append(proc.stdout.decode('utf8','backslashreplace').replace('\r\n','\n'))
            if proc.returncode:
                print('\n'.join(out))
                raise RuntimeError(f'{cmd[0]} exit {proc.returncode}')
    return '\n'.join(out)+'\n'


def check(log):
    def require(ok,msg):
        if not ok:
            raise ValueError(msg)
    digest=hashlib.sha256(SRC.read_bytes()).hexdigest()
    require(log.startswith(f'SHA256 {digest} {SRC.name}\n'),'source changed')
    require(all(log.count('\n$ '+' '.join(cmd)+'\n')==1 for cmd in COMMANDS),'commands')
    require('Vivado Simulator v2023.2' in log and 'xsim v2023.2' in log,'version')
    require(not re.search(r'^(?:(?:CRITICAL )?WARNING|ERROR|FATAL):', log, re.I|re.M),'tool diagnostic')
    formats=[('DEFAULT',20,'25000'),('NS',12,'25.00 ns'),('PS',12,'25000 ps'),
             ('BARE',0,'25000'),('SCOPE_MATCH',0,'25')]
    expected=[f'{key} raw=25 padded=[{value:>{width}}] compact=[{value}] real=[{value}] literal=[{value} ns]'
              for key,width,value in formats]+['RESULT raw=25']
    require(log.count('run -all\n')==1 and log.count('$finish called at time')==1 and
            'Time resolution is 1 ps\nrun -all\n'+'\n'.join(expected)+'\n$finish called at time : 25 ns :' in log,
            'time format, padding, raw value or finish changed')
    require(log.count('Exiting xsim at')==1 and
            re.findall(r'^(?:DEFAULT|NS|PS|BARE|SCOPE_MATCH|RESULT) .+$',log,re.M)==expected,
            'duplicated sample or exit missing')


if __name__=='__main__':
    if sys.argv[1:] not in ([],['--audit']):
        raise SystemExit('Usage: python run.py [--audit]')
    saved=HERE/'format-probe.log'
    log=saved.read_text(encoding='utf8') if '--audit' in sys.argv else simulate()
    check(log)
    print(log.split('run -all\n')[-1].split('$finish called at time')[0],end='')
    print('PASS', 'archive' if '--audit' in sys.argv else 'fresh simulation')
