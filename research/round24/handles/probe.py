"""Run exactly the class argument examples stored in labs/exercises with Verilator."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
LABS = HERE.parents[2] / 'labs'
EX = LABS / 'exercises'
CASES = ('handle-input','handle-inout')


def build():
    if os.name == 'nt':
        subprocess.run(['wsl.exe','-d','Ubuntu-20.04','-e','/usr/bin/python3','-s','-B','probe.py'],
                       cwd=HERE,check=True)
        return
    sys.path.insert(0,str(LABS/'credit'))
    import runtime
    folder = HERE/'.runs'
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir='/tmp',prefix='handles-') as tmp:
        wd = Path(tmp)
        with (folder/'tools.log').open('w') as tools:
            env = runtime.stage(wd,tools)
        env['MAKEFLAGS'] += ' -s'
        for name in CASES:
            data = (EX/'src'/(name+'.sv')).read_bytes()
            (wd/'exercise.sv').write_bytes(data)
            with (folder/(name+'.log')).open('w',encoding='utf8') as log:
                print('SHA256',hashlib.sha256(data).hexdigest(),name+'.sv',file=log)
                for cmd in [['verilator','--version'],
                            ['verilator','--binary','--timing','-j','4','--top-module','experiment',
                             '--timescale','1ns/1ps','--Mdir',name,'exercise.sv'],
                            ['./'+name+'/Vexperiment']]:
                    print('$',*cmd,file=log,flush=True)
                    run=subprocess.run(cmd,cwd=wd,env=env,stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT,timeout=180)
                    print(run.stdout.decode('utf8').replace(tmp,'<build>').rstrip(),file=log)
                    print('EXIT',run.returncode,file=log)
                    run.check_returncode()
            print('Ran',name,flush=True)


if __name__ == '__main__':
    build()
