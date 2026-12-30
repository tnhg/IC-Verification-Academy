"""Check both captured simulators and the exact input shared between them."""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def require(ok,why):
    if not ok:
        raise ValueError(why)


def verify(rerun=False):
    pins=json.loads((HERE/'evidence.json').read_text('utf8'))
    require(len(pins)==6,'Wrong files')
    for name in ('handle-input','handle-inout'):
        sha=pins[name+'.sv']['sha']
        for tag,path in [('',ROOT/'labs/exercises/src'/(name+'.sv')),
                         ('xsim-',ROOT/'labs/exercises/logs'/(name+'.log')),
                         ('verilator-',HERE/(name+'.log'))]:
            file=tag+path.name
            require(pins[file]==dict(file=path.relative_to(ROOT).as_posix(),
                                     sha=sha256(path.read_bytes()).hexdigest()),file)
            if not tag:
                continue
            is_v=tag=='verilator-'
            if rerun:
                path=(HERE/'.runs' if is_v else ROOT/'labs/exercises/.build')/path.name
            src=path.read_text('utf8')
            require(src.startswith('SHA256 '+sha+' '+('' if is_v else 'src/')+name+'.sv\n'),file)
            if is_v:
                require('Verilator 5.052 2026-09-05 rev ea338be98e1e838d3518809ce8899f85a009963c' in src
                        and '\n$ ./'+name+'/Vexperiment\n' in src and 'Verilog $finish' in src
                        and re.findall('^EXIT .+$',src,re.M)==['EXIT 0']*3
                        and not re.search(r'^%(?:Error|Warning)',src,re.M),file)
            else:
                require('2023.2' in src and '$finish called at time' in src,file)
            if name=='handle-input':
                expected=['INPUT local=17 caller=9 old=9',f'REF local=17 caller={17 if is_v else 9} old=9',
                          'RESULT a=9 old_a=9 b=17 old_b=9']
            else:
                expected=[f'DURING a=8 b={12 if is_v else 8}', 'RESULT a=12 b=12 saved_a=8 saved_b=8']
            require(re.findall('^(?:INPUT|REF|DURING|RESULT) .+$',src,re.M)==expected,file)
    print('PASS 2 shared class examples, 4 simulator runs, 2 intermediate differences, identical final values')


if __name__=='__main__':
    verify('--rerun' in sys.argv)
