"""Reproduce the two UVM ALU tests with an extra passive pin observer."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
UVM=BASE.parent/'uvm'
RTL='rtl/alu.sv'
NORMAL='bus.cmd.a + bus.cmd.b'
FAULT='bus.cmd.a - bus.cmd.b'
COMMIT='b64fdf16bda2dfb3ab7eff975551c45f1d624c5c'
TESTS=('add_test','random_test')
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def launch(work,argv):
    tool=shutil.which(argv[0])
    if not tool:
        raise RuntimeError('Vivado 2023.2 bin missing on PATH: '+argv[0])
    env=os.environ.copy()
    if os.name=='nt':
        env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    proc=subprocess.run([tool,*argv[1:]],cwd=work,env=env,timeout=180,stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    out=proc.stdout.decode('utf8',errors='backslashreplace').replace('\r\n','\n')
    out=out.replace(work.as_posix(),'<work>').replace(str(work),'<work>')
    out=re.sub(r'(?m)^Running: .*?xelab\.exe ', 'Running: xelab ', out)
    out=re.sub(r'(?m)[A-Z]:[^\n ]*?xlnx_uvm_package.sv','<uvm>/xlnx_uvm_package.sv',out)
    out='$ '+' '.join(argv)+'\n'+out.rstrip()+'\nEXIT '+str(proc.returncode)+'\n'
    need(proc.returncode==0,out[-2000:])
    return out


def inline(src):
    text=src.decode('utf8')
    start='        b = `ALU.cmd.b;'
    finish='        if (`ALU.res !== expected)'
    need(text.count(start)==text.count(finish)==1,'probe anchor')
    text=text.replace(start,start+'\n'+
         '        if (n<5) $display("AT_REQ ns=%0d id=%0d op=%0d a=%0d b=%0d",$time,n+1,`ALU.cmd.op,a,b);')
    text=text.replace(finish,
         '        if (n<5) $display("AT_RES ns=%0d id=%0d done=%b result=%04h",$time,n+1,`ALU.done,`ALU.res);\n'+finish)
    return text.encode('utf8')


def simulate(mode,fault,out):
    key=mode+'.'+('fault' if fault else 'normal')
    with tempfile.TemporaryDirectory(dir=out,prefix='sim-') as tmp:
        work=Path(tmp)
        need((UVM/'alu/commit').read_text('ascii').strip()==COMMIT,'ALU revision')
        for part in ('rtl','tb'):
            shutil.copytree(UVM/'alu'/part,work/part)
        shutil.copyfile(UVM/'checks/alu.sv',work/'lab_probe.sv')
        if mode=='side':
            shutil.copyfile(BASE/'trace.sv',work/'trace.sv')
        elif mode=='inline':
            p=work/'lab_probe.sv'
            p.write_bytes(inline(p.read_bytes()))
        if fault:
            raw=(work/RTL).read_bytes()
            need(raw.count(NORMAL.encode())==1,'mutation site')
            (work/RTL).write_bytes(raw.replace(NORMAL.encode(),FAULT.encode()))
        build='ALU '+COMMIT+' '+key+'\n'
        for s in sorted(work.rglob('*')):
            if s.is_file():
                build+=f'SHA256 {digest(s)} {s.relative_to(work).as_posix()}\n'
        build+=launch(work,'xvlog -sv -L uvm -i tb tb/alu_pkg.svh rtl/alu.sv tb/alu_if.sv tb/alu_tb_top.sv lab_probe.sv'.split()+(['trace.sv'] if mode=='side' else []))
        build+=launch(work,'xelab -timescale 1ns/1ps -L uvm alu_tb_top lab_probe'.split()+(['first_commands'] if mode=='side' else [])+['-s','alu_lab','--debug','off','-mt','4'])
        (out/(key+'.build.log')).write_bytes(build.encode('utf8'))
        for test in TESTS:
            args='-testplusarg UVM_TESTNAME='+test+'\n'
            (work/'plus.args').write_bytes(args.encode('ascii'))
            body='ALU '+COMMIT+' '+key+' '+test+'\n'+args
            body+=launch(work,'xsim alu_lab -sv_seed 1 -runall -f plus.args'.split())
            (out/(key+'.'+test+'.log')).write_bytes(body.encode('utf8'))
            print(test,key,*[row for row in body.splitlines() if row.startswith(('AT_','PIN_','ALU_CHECK','Fatal:'))],sep='\n',flush=True)

def main():
    from audit import audit, NAMES
    pins=json.loads((BASE/'evidence.json').read_text('utf8'))
    need(set(pins)=={'logs/'+p for p in NAMES}|{'trace.sv','inline.sv'},'ALU evidence inventory')
    need(inline((UVM/'checks/alu.sv').read_bytes())==(BASE/'inline.sv').read_bytes(),'Classroom probe differs')
    need(all(digest(BASE/path)==sha for path,sha in pins.items()),'Unexpected ALU classroom files')
    audit()
    output=BASE/'.runs'
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output,prefix='checks-') as tmp:
        out=Path(tmp)
        for mode in ('base','inline','side'):
            for fault in (False,True):
                simulate(mode,fault,out)
        audit(out)
        for p in out.glob('*.log'):
            p.replace(output/p.name)
    print('PASS 6 builds | 12 ALU UVM runs | 6 negative controls | confirmed command and return timing')


if __name__=='__main__':
    main()
