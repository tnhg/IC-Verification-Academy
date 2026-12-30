"""XSim cross-check for the identical top, timing, pattern, and short startup bench."""
from pathlib import Path
import argparse
import json
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
RTL=BASE.parents[2]/'labs/vga/vendor/vga/rtl'
SOURCES=[RTL.parent.parent.parent/'startup.v',RTL/'vga_timing.v',RTL/'test_pattern.v',RTL/'vga_top.v']


def probe(as_sv):
    lines=[]
    env=os.environ.copy()
    env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    with tempfile.TemporaryDirectory() as tmp:
        for path in SOURCES:
            lines.append('SHA256 '+hashlib.sha256(path.read_bytes()).hexdigest()+' '+path.name)
            shutil.copyfile(path,Path(tmp)/path.name)
        opts=['-sv'] if as_sv else []
        for args in [['xvlog',*opts,*[x.name for x in SOURCES]],['xelab','-mt','off','startup','-s','startsim'],
                     ['xsim','startsim','-sv_seed','1','-runall']]:
            cp=subprocess.run([shutil.which(args[0]),*args[1:]],env=env,cwd=tmp,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
            body=cp.stdout.decode('utf8','replace').replace('\r','').replace(tmp,'<work>').replace(Path(tmp).as_posix(),'<work>')
            body=re.sub(r'(?m)^Running: .*?[/\\]xelab\.exe ','Running: xelab ',body)
            lines+=['$ '+' '.join(args),body.rstrip(),'EXIT '+str(cp.returncode)]
            if cp.returncode:raise RuntimeError(body[-1200:])
    return '\n'.join(lines)+'\n'


def check(text,sv):
    cmds=['$ xvlog '+('-sv ' if sv else '')+' '.join(path.name for path in SOURCES),
          '$ xelab -mt off startup -s startsim','$ xsim startsim -sv_seed 1 -runall']
    assert text.startswith(''.join('SHA256 '+hashlib.sha256(p.read_bytes()).hexdigest()+' '+p.name+'\n' for p in SOURCES))
    assert re.findall(r'(?m)^\$ .+$',text)==cmds
    assert re.findall(r'(?m)^EXIT .+$',text)==['EXIT 0']*3
    assert not re.search(r'(?im)^(?:ERROR|FATAL|WARNING|CRITICAL WARNING):',text)
    assert re.findall('(?m)^BOOT .+$',text)==[
        'BOOT ns=10 x=0 active=0 col=0 bars=ff colour=ff rgb=00',
        'BOOT ns=40 x=0 active=1 col=0 bars=ff colour=ff rgb=00',
        'BOOT ns=80 x=1 active=1 col=0 bars=ff colour=ff rgb=ff',
        'BOOT ns=120 x=2 active=1 col=0 bars=ff colour=ff rgb=ff',
        'BOOT PASS']
    assert '$finish called at time : 120 ns' in text


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--audit',action='store_true')
    group.add_argument('--record',action='store_true')
    args=parser.parse_args()
    entries={}
    for mode in (False,True):
        name='xsim-sv.log' if mode else 'xsim-v.log'
        output=(BASE/name).read_text('utf8') if args.audit else probe(mode)
        if not args.audit:
            (BASE/'.build').mkdir(exist_ok=True)
            (BASE/'.build'/name).write_bytes(output.encode())
        check(output,mode)
        entries[name]=output
        print('PASS',name,'BOOT 10/40/80/120ns | 80 ns first=ff',flush=True)
    sums={name:hashlib.sha256(raw.encode()).hexdigest() for name,raw in entries.items()}
    if args.record:
        for name,raw in entries.items():
            (BASE/name).write_bytes(raw.encode())
        (BASE/'evidence.json').write_bytes((json.dumps(sums,indent=2)+'\n').encode())
    if args.audit:
        assert json.loads((BASE/'evidence.json').read_bytes())==sums
