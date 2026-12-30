"""Independently verify SPI pins in all modes, plus a controlled stale-label example."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SPI = ROOT/'labs/sv/spi'
RTL = SPI/'Verilog/source/SPI_Master.v'
TB = SPI/'Verilog/sim/SPI_Master_TB.sv'
PROBE = HERE/'probe.sv'
OUT = HERE/'.runs'
NAME = 'SPI_Master_TB'
SIGNALS = ('r_Clk','w_SPI_Clk','w_SPI_MOSI','r_Master_TX_Byte',
           'r_Master_TX_DV','w_Master_TX_Ready','r_Master_RX_DV','r_Master_RX_Byte')


def need(ok, what):
    if not ok:
        raise ValueError(what)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source():
    need(sha(RTL.read_bytes())=='61bcaf5c4f81ef1f6bb247114ac51155e32ed714eca371f207a0793928771842','RTL')
    need(sha(TB.read_bytes())=='91b380a0681502ef0d79a56c3237c6bed6782a4b97ffad6e8dd0dc31b200e55d','TB')
    text=TB.read_text('ascii')
    old="SendSingleByte(8'hC1);"
    need(text.count(old)==1 and old in text.splitlines()[74],'Stimulus moved')
    return text.replace(old,"SendSingleByte(8'h41);")


def execute(mode):
    updated=source()
    OUT.mkdir(exist_ok=True)
    env=dict(os.environ)
    env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    top='byte_scope' if mode=='all' else NAME
    with tempfile.TemporaryDirectory(dir=OUT,prefix='spi-') as tmp:
        work=Path(tmp)
        shutil.copyfile(RTL,work/RTL.name)
        if mode=='all':
            shutil.copyfile(PROBE,work/'bench.sv')
        elif mode=='label':
            (work/'bench.sv').write_bytes(updated.encode('ascii'))
        else:
            shutil.copyfile(TB,work/'bench.sv')
        log=['BENCH '+mode+' '+sha((work/'bench.sv').read_bytes()),'RTL '+sha(RTL.read_bytes())]
        for cmd in (['xvlog','-sv',RTL.name,'bench.sv'],
                    ['xelab','-debug','typical','-timescale','1ns/1ps','-s','wave',top],
                    ['xsim','wave','-runall']):
            r=subprocess.run([shutil.which(cmd[0]) or cmd[0],*cmd[1:]],cwd=work,env=env,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
            text=r.stdout.decode('utf-8','replace').replace('\r\n','\n')
            for path in [str(work),work.as_posix()]:
                text=re.sub(re.escape(path),'<sim>',text,flags=re.I)
            log.extend(['$ '+' '.join(cmd),text.rstrip(),'EXIT '+str(r.returncode)])
            (OUT/(mode+'.log')).write_bytes(('\n'.join(log)+'\n').encode())
            need(r.returncode==0 and not re.search(r'(?im)^(warning|error|fatal|fatal_error):',text),cmd[0]+' '+text[-400:])
        need('$finish called at time' in text,'Missing finish')
        if top==NAME:
            shutil.copyfile(work/'dump.vcd',OUT/(mode+'.vcd'))
        print('Simulation completed',mode,flush=True)


def decode(path):
    ids,hist,depth,t={},{k:[] for k in SIGNALS},0,0
    raw=path.read_text('ascii')
    need(re.search(r'\$timescale\s+1ps\s+\$end',raw),'VCD time unit')
    for line in raw.splitlines():
        if line.startswith('$scope '):
            depth+=1
        elif line.startswith('$upscope '):
            depth-=1
        elif line.startswith('$var ') and depth==1:
            code,sig=line.split()[3:5]
            if sig in hist:
                need(sig not in ids.values() and code not in ids,'Duplicate port')
                ids[code]=sig
        elif line.startswith('#'):
            new=int(line[1:])
            need(new>=t and new%1000==0,'Non-monotone VCD or fractional ns')
            t=new
        elif line[:1] in ('0','1','b','x','z'):
            v,code=line[1:].split() if line[0]=='b' else (line[0],line[1:])
            if code in ids:
                h=hist[ids[code]]
                if not h or h[-1][1]!=v:
                    h.append((t//1000,v))
    need(len(ids)==len(hist) and all(h and h[0][0]==0 for h in hist.values()),'Missing port')
    return hist


def trace(root,key):
    h=decode(root/(key+'.vcd'))
    def at(sig,ns):
        return next(v for t,v in reversed(h[sig]) if t<=ns)
    clock,serial,pin,tx,dv,ready,recv,rx=SIGNALS
    need(h[clock]==[(i*2,str(i%2)) for i in range(462)],'Main clock')
    need(h[serial][0]==(0,'1') and len(h[serial])==49,'Mode 3 edge count')
    out=[]
    data=[0xc1 if key=='original' else 0x41,0xbe,0xef]
    for sig,offset in [(dv,82),(recv,346)]:
        need(h[sig]==[(0,'0')]+[(offset+i*268+4*j,str(1-j)) for i in range(3) for j in range(2)],sig)
    for i,w in enumerate(data):
        accept=86+268*i
        edges=h[serial][1+16*i:17+16*i]
        need(edges==[(accept+20+16*j,str(j%2)) for j in range(16)],'SCLK phase')
        need(at(dv,accept-1)==at(ready,accept-1)=='1' and at(ready,accept)=='0','TX accept')
        value=int(at(tx,accept-1),2)
        samples=[t for t,level in edges if level=='1']
        bits=''.join(at(pin,t-1) for t in samples)
        finish=samples[-1]
        actual=int(at(rx,finish),2)
        need(at(ready,finish)=='1' and at(recv,finish)=='1','RX finish')
        need(value==w==actual and bits==format(w,'08b'),'SPI data')
        need(all(at(pin,t-1)==at(pin,t) for t in samples),'Input changed on sampling edge')
        out.append(f"FRAME {i+1} accept={accept} tx={value:02x} samples={','.join(map(str,samples))} "
                   f"bits={bits} dv={finish} rx={actual:02x}")
    return out


def verify(root,emit=False):
    header=source()
    frames=[]
    for name,bench,top in [('original',TB.read_bytes(),NAME),('label',header.encode('ascii'),NAME),
                          ('all',PROBE.read_bytes(),'byte_scope')]:
        log=(root/(name+'.log')).read_text('utf8')
        need(log.startswith('BENCH '+name+' '+sha(bench)+'\nRTL '+sha(RTL.read_bytes())+'\n'),'Bench hash')
        commands=[f'xvlog -sv {RTL.name} bench.sv',f'xelab -debug typical -timescale 1ns/1ps -s wave {top}',
                  'xsim wave -runall']
        need(re.findall(r'^\$ (.+)$',log,re.M)==commands and log.count('EXIT 0\n')==3
             and log.count('Built simulation snapshot wave')==1 and log.count('Exiting xsim at')==1
             and 'Vivado Simulator v2023.2' in log and 'xsim v2023.2' in log and log.endswith('EXIT 0\n')
             and not re.search(r'(?im)^(error|warning|fatal|fatal_error):',log),'Incomplete XSim flow')
        need(log.count('run -all\n')==1 and log.count('$finish called at time')==1,'Run termination')
        body,ending=log.split('run -all\n')[1].split('$finish called at time : ')
        need(ending.startswith(('171601' if name=='all' else '922')+' ns :'),'Finish time')
        if name!='all':
            expected='c1' if name=='original' else '41'
            need(body.splitlines()==['Sent out 0xC1, Received 0x'+expected,
                                     'Sent out 0xBE, Received 0xbe','Sent out 0xEF, Received 0xef'],'Print vs RX')
            frames.extend([name+'.vcd',*trace(root,name)])
            continue
        rows=body.splitlines()
        need(rows.pop()=='BYTE_END modes=4 frames=1024 edges=16384 samples=8192','Sweep totals')
        need(len(rows)==1024,'Frame count')
        for idx,line in enumerate(rows):
            word,mode=divmod(idx,4)
            accept=85+670*word
            edge=accept+50
            first=edge+40*(mode%2)
            last=first+7*80
            b=format(word,'08b')
            pins=''.join(c*2 for c in b)
            if mode%2==0:
                # On the last non-sampling edge this implementation wraps the bit index.
                pins=pins[1:]+b[0]
            want=(f'BYTE mode={mode} tx={word:02x} accept={accept} edge1={edge} pins={pins} '
                  f'sample1={first} bits={b} last={last} dv={last} rx={word:02x}')
            need(line==want,f'Frame {word} mode {mode}')
    text='\n'.join(frames)+'\n'
    if emit:
        (root/'ports.log').write_bytes(text.encode('ascii'))
    need((root/'ports.log').read_text('ascii')==text,'Pins disagree with VCD')
    return text


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit',action='store_true')
    args=parser.parse_args()
    evidence=HERE/'logs'
    if not args.audit:
        for mode in ['all','original','label']:
            execute(mode)
        fresh=verify(OUT,True)
        need(fresh==verify(evidence),'Archive mismatch')
    manifest=json.loads((HERE/'evidence.json').read_bytes())
    need(set(manifest)=={'all.log','original.log','label.log','original.vcd','label.vcd','ports.log'},'File set')
    for name,digest in manifest.items():
        need(sha((evidence/name).read_bytes())==digest,name+' changed')
    print(verify(evidence),end='')
    print('PASS 1024 frames, 16384 serial edges, 8192 samples, 6 mode-3 VCD frames, 1 stale label')


if __name__=='__main__':
    main()
