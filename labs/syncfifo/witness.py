"""Run the upstream RTL twice. Verify every measurement against per-prefix counts."""
from pathlib import Path
from shutil import copyfile
from subprocess import PIPE, STDOUT, run
import re

ROOT=Path(__file__).resolve().parent
MODES=('normal','BUG_1')


def expected(n,mask,fault):
    bits=f'{mask:0{n}b}'
    # Independent closed form: number of ones seen so far, saturated or wrapped.
    def count(i):
        total=bits[:i].count('1')
        return total%4 if fault else min(total,2)
    for t,b in enumerate(bits,1):
        yield (f'TRACE n={n} mask={mask} t={t} wr={b} pre={count(t-1)} '
               f'full={int(count(t-1)==2)} after={count(t)}')


def verify(body):
    lines=iter(body.splitlines())
    def need(text):
        row=next(lines,None)
        if row!=text:
            raise ValueError(f'Expected {text} but found {row}')
    for mode in MODES:
        need('RTL '+mode)
        for n in range(2,7):
            for mask in range(1<<n):
                for line in expected(n,mask,mode=='BUG_1'):
                    need(line)
        need('DONE paths=124 edges=640')
        if not re.fullmatch(r'witness\.sv:\d+: \$finish called at 7646000 \(1ps\)',next(lines,'')):
            raise ValueError('Unexpected simulation end')
    if next(lines,None) is not None:
        raise ValueError('Unexpected data beyond the two runs')


def capture(work,env):
    copyfile(ROOT/'witness.sv',work/'witness.sv')
    outputs=[]
    for mode in MODES:
        flags=['-DBUG_1'] if mode=='BUG_1' else []
        cmd=['iverilog','-g2012','-s','witness',*flags,'-o','witness.vvp','rtl/sync_fifo.v','witness.sv']
        for compile_step,args in enumerate([cmd,['vvp','witness.vvp']]):
            p=run(args,cwd=work,env=env,text=True,stdout=PIPE,stderr=STDOUT,timeout=30)
            if p.returncode or not compile_step and p.stdout:
                raise ValueError(f'{mode} command failed: {p.stdout[-350:]}')
        outputs.append('RTL '+mode+'\n'+p.stdout)
    body=''.join(outputs)
    verify(body)
    return body
