"""Default VGA timing module vs shifted-but-equal-width negative control."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent
HDL=ROOT.parent/'vga/vendor/vga/rtl/vga_timing.v'
STEPS=(('xvlog','vga_timing.v'),('xvlog','-sv','window.sv'),
       ('xelab','-mt','off','window','-s','pulsewin'),
       ('xsim','pulsewin','-sv_seed','1','-runall'))
LOG=ROOT/'logs/window.log'


def check(ok,message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def header():
    check(digest(HDL)=='2c6144a9a7dd7ef029ed573afca735fe9f8925a0387463a4f98e566f1c8782a0','RTL drift')
    return ''.join(f'SHA256 {digest(p)} {p.name}\n' for p in [HDL,ROOT/'window.sv'])


def simulate():
    (ROOT/'.build').mkdir(exist_ok=True)
    text=header()
    with tempfile.TemporaryDirectory(dir=ROOT/'.build') as work:
        for file in [HDL,ROOT/'window.sv']:
            shutil.copy2(file,work)
        env=os.environ.copy()
        env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
        for cmd in STEPS:
            exe=shutil.which(cmd[0])
            check(exe,'Missing '+cmd[0])
            out=subprocess.run([exe,*cmd[1:]],cwd=work,timeout=240,env=env,stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            body=out.stdout.decode('utf8','replace').replace('\r','').replace(work,'<work>').replace(Path(work).as_posix(),'<work>')
            body=re.sub(r'(?m)^Running: .+?[/\\]xelab\.exe ','Running: xelab ',body)
            text+='$ '+' '.join(cmd)+'\n'+body.rstrip()+'\nEXIT '+str(out.returncode)+'\n'
            (ROOT/'.build/latest.log').write_bytes(text.encode())
            check(not out.returncode,body[-800:])
    return text


def level(x):
    return '01' if x==656 else '00' if 657<=x<=751 else '10' if x==752 else '11'


def records():
    for x in range(800):
        for t in range(4*x,4*x+4):
            if 2619<=t<=2635:
                prev=x-1
                en=int(t%4==3)
                yield f'EDGE tick={t} en={en} before={level(prev)} after={level(prev+en)} x={prev+en}'
        yield f'COL x={x} de={int(x<640)} h={level(x)}'
    for y in range(525):
        yield f'LINE y={y} vs={int(y not in (490,491))} base=96 later=96 diffs={2*(y+1)}'
    yield 'WRAP x=0 y=0 de=1 h=11 v=1'
    yield 'RESULT accepted=420001 held=1260003 visible=307200 vs_low=1600 first=656 differences=1050'


def verify(text):
    check(text.startswith(header()),'sources')
    check(re.findall(r'(?m)^\$ (.+)$',text)==[' '.join(cmd) for cmd in STEPS],'commands')
    check(re.findall(r'(?m)^EXIT .+$',text)==['EXIT 0']*4 and text.endswith('EXIT 0\n'),'exit')
    check(not re.search(r'(?im)^\s*(?:(?:CRITICAL )?WARNING|ERROR|FATAL):',text),'diagnostics')
    ls=text.splitlines()
    start=ls.index('run -all')+1
    expected=list(records())
    check(ls[start:start+len(expected)]==expected and len(re.findall(r'(?m)^(?:COL|LINE|WRAP|EDGE|RESULT)\b',text))==len(expected),'traces')
    check(text.count('$finish')==1 and ls[start+len(expected)].startswith('$finish called at time : 16800035001 ps :'),'finish')
    print('PASS pulsewin | enabled 420001 holds 1260003 | 525 rows 96 low each | 1050 mismatches | first at 656')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--audit',action='store_true')
    group.add_argument('--record',action='store_true')
    args=parser.parse_args()
    text=LOG.read_text('utf8') if args.audit else simulate()
    verify(text)
    pins=ROOT/'evidence.json'
    if args.record:
        LOG.parent.mkdir(exist_ok=True)
        LOG.write_bytes(text.encode())
        pins.write_bytes((json.dumps({p.name:digest(p) for p in (LOG,ROOT/'window.sv',HDL)},indent=2)+'\n').encode())
    if args.audit:
        check(json.loads(pins.read_bytes())=={p.name:digest(p) for p in (LOG,ROOT/'window.sv',HDL)},'pins')
