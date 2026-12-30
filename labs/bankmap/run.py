"""Exercise the upstream address splitter with and without its alias hook."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from audit import BASE, RTL, check, commands, digest, header


def simulate(fault,tmp):
    name='fault' if fault else 'normal'
    work=tmp/name
    work.mkdir()
    for p in (RTL,BASE/'sweep.sv'):
        shutil.copyfile(p,work/p.name)
    env=os.environ.copy()
    env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    body=header(fault)
    for command in commands(fault):
        exe=shutil.which(command[0])
        if not exe:
            raise RuntimeError('Missing '+command[0])
        result=subprocess.run([exe,*command[1:]],cwd=work,env=env,timeout=150,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        text=result.stdout.decode('utf8','backslashreplace').replace('\r','').replace(work.as_posix(),'<work>').replace(str(work),'<work>')
        text=re.sub(r'(?m)^Running: .+?[/\\]xelab\.exe ','Running: xelab ',text)
        body+='$ '+' '.join(command)+'\n'+text.rstrip()+'\nEXIT '+str(result.returncode)+'\n'
        if result.returncode:
            raise RuntimeError(text[-1800:])
    (BASE/'.build'/(name+'.log')).write_bytes(body.encode())
    print(check(body,fault),flush=True)
    return name+'.log',body


def main(record):
    tmp=BASE/'.build'
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        pairs=dict(simulate(b,Path(folder)) for b in (False,True))
    if record:
        (BASE/'logs').mkdir(exist_ok=True)
        pins={}
        for name,body in pairs.items():
            f=BASE/'logs'/name
            f.write_bytes(body.encode())
            pins['logs/'+name]=digest(f)
        pins['sweep.sv']=digest(BASE/'sweep.sv')
        (BASE/'evidence.json').write_bytes((json.dumps(pins,indent=2)+'\n').encode())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',action='store_true')
    main(parser.parse_args().record)
