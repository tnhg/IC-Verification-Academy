"""Run the four-edge exercise over every input vector without touching the archive."""
from pathlib import Path
import subprocess
import hashlib
import tempfile
import shutil
import os
import sys
import re

HERE=Path(__file__).resolve().parent
SRC=HERE/'edge.sv'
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
    def require(ok,reason):
        if not ok:
            raise ValueError(reason)
    digest=hashlib.sha256(SRC.read_bytes()).hexdigest()
    require(log.startswith(f'SHA256 {digest} {SRC.name}\n'),'source changed')
    require(re.findall(r'^\$ (.*)$',log,re.M)==[' '.join(cmd) for cmd in COMMANDS],'commands')
    require('Vivado Simulator v2023.2' in log and 'xsim v2023.2' in log,'version')
    require(not re.search(r'^(?:(?:CRITICAL )?WARNING|ERROR|FATAL):',log,re.I|re.M),'tool diagnostics')
    expected=[]
    diffs=0
    for pattern in range(16):
        bits=format(pattern,'04b')
        for step,d in enumerate(bits,1):
            old='0' if step==1 else bits[step-2]
            ns=pattern*50+step*10+5
            diffs+=old!=d
            expected.append(f'SAMPLE bits={bits} step={step} edge_ns={ns} d={d} before={old} '
                            f'zero={old} after={d} read_ns={ns+1}')
    require(diffs==32,'reference')
    expected.append('RESULT patterns=16 samples=64 zero_diff=32')
    require(log.count('run -all\n')==log.count('$finish called at time')==log.count('Exiting xsim at')==1,
            'incomplete or repeated run')
    require('Time resolution is 1 ps\nrun -all\n'+'\n'.join(expected)+'\n$finish called at time : 796 ns :' in log,
            'incorrect D, Q, timestamp or summary')
    require(re.findall(r'^(?:RESULT|SAMPLE)\b.*$',log,re.M)==expected,'extra records')


def main():
    if sys.argv[1:] not in ([],['--audit']):
        raise SystemExit('Usage: python run.py [--audit]')
    audit='--audit' in sys.argv
    log=(HERE/'edge.log').read_text('utf8') if audit else simulate()
    check(log)
    if audit:
        attempts=[log.replace('zero=0','zero=1',1),log.replace('before=1','before=x',1),
                  log.replace('edge_ns=15 ','edge_ns=16 ',1),log.replace('after=0','after=1',1),
                  log.replace('step=1 ','step=2 ',1),log.replace('zero_diff=32','zero_diff=31'),
                  log.replace('SAMPLE bits=1111','SAMPLE bits=0001',1),log.replace('Exiting xsim',''),
                  log.replace('$finish','NOFINISH',1),log.replace('SHA256','SHA',1),
                  log+'SAMPLE extra\n',log+'ERROR: execution failed\n']
        for bad in attempts:
            try:
                check(bad)
            except ValueError:
                continue
            raise ValueError('Malformed archive accepted')
        print('PASS edge: 12 damaged traces rejected')
    print('PASS edge:', 'archive' if audit else 'fresh simulation', '16 vectors, 64 edges, 32 transitions')


if __name__=='__main__':
    main()
