"""Run an integer-only student stimulus plan through four real RTL instances."""
from pathlib import Path
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

if __package__:
    from .models import validate, REFERENCE, metrics, first_mismatch, reduce_rows, HERE
    from .hdl import design, bench
else:
    from models import validate, REFERENCE, metrics, first_mismatch, reduce_rows, HERE
    from hdl import design, bench

IV=HERE.parent/'bonus/.runtime/usr'


def check_vcd(case, result):
    """Read back the top-level Icarus VCD independently from the console samples."""
    body=result['vcd']
    if not re.search(r'\$timescale\s+1ps\s+\$end',body):
        raise RuntimeError('波形时间单位不是 1 ps。')
    declared=re.findall(r'(?m)^\$var \w+ (\d+) (\S+) (\w+) ',body)
    variables={symbol:name for _,symbol,name in declared}
    widths={name:int(w) for w,_,name in declared}
    project=case['project']
    inputs=[s[0] for s in case['signals']]
    outputs=['baseline','fault_a','fault_b','fault_c']
    required={'clk':1,**{s[0]:s[1] for s in case['signals']},**{o:case['output'][1] for o in outputs}}
    if project in ('rr','seqdet'):
        required['rst_n']=1
    if (len(declared)!=len(variables) or len(declared)!=len(widths)
        or any(widths.get(k)!=v for k,v in required.items()) or body.count('$enddefinitions $end')!=1):
        raise RuntimeError('波形中的触发、复位或采样信号不完整。')
    values={}
    samples={}
    transitions={'clk':[],'rst_n':[]}
    last=-1
    for line in body.splitlines():
        if line.startswith('#'):
            tick=int(line[1:])
            if tick<=last:
                raise RuntimeError('波形时间不连续。')
            if last>=0:
                samples[last]=values.copy()
            last=tick
        elif line[:1] in ('0','1','x','z','b'):
            if line.startswith('b'):
                bits,token=line[1:].split()
            else:
                bits,token=line[0],line[1:]
            if token in variables:
                name=variables[token]
                values[name]=int(bits,2) if re.fullmatch('[01]+',bits) else None
                if name in transitions:
                    transitions[name].append((last,values[name]))
    samples[last]=values.copy()
    preamble=8 if project=='ram' else 1
    cycles=preamble+len(result['vectors'])
    if transitions['clk']!=[(5000*k,k%2) for k in range(cycles*2+1)] or last!=cycles*10000:
        raise RuntimeError('波形中的时钟边沿不完整。')
    if project in ('rr','seqdet') and transitions['rst_n']!=[(0,0),(10000,1)]:
        raise RuntimeError('复位未按计划释放。')
    if project in ('ram','pwm'):
        for j in range(preamble):
            expected=[1,j,0,0] if project=='ram' else [1,0]
            if [samples[5000+10000*j].get(s) for s in inputs]!=expected:
                raise RuntimeError('初始化输入不完整。')
    before=case['project']=='rr'
    for k,(row,trace) in enumerate(zip(result['vectors'],result['trace'])):
        sample=(result['sample0']+10*k)*1000
        recent=max((t for t in samples if t<=sample),default=-1)
        read=samples.get(recent,{})
        edge=sample+(1000 if before else -1000)
        if (read.get('clk')!=int(not before) or samples.get(edge,{}).get('clk')!=1 or
                any([s.get(name) for name in inputs]!=row for t,s in samples.items() if edge-5000<=t<edge+5000) or
                [read.get(n) for n in inputs+outputs]!=row+trace):
            raise RuntimeError('第 %d 拍波形与端口记录不一致。'%(k+1))


def parse(case, vectors, text):
    """No X/Z, duplicate, missing or mistimed observations are admissible."""
    keys=[s for s in text.splitlines() if s.startswith('SAMPLE')]
    project=case['project']
    sample0={'seqdet':16,'pwm':16,'rr':14,'ram':86}[project]
    if (len(keys)!=len(vectors) or text.splitlines()!=
        ['VCD info: dumpfile trace.vcd opened for output.',*keys,'END_STIMULUS']):
        raise RuntimeError('采样数量不完整。')
    trace=[]
    for pos,(line,model) in enumerate(zip(keys,REFERENCE[project](vectors))):
        m=re.fullmatch(r'SAMPLE (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',line)
        if not m or int(m[1])!=pos+1 or int(m[2])!=sample0+10*pos:
            raise RuntimeError('第 %d 拍存在不确定的输出或采样时刻错误。'%(pos+1))
        values=list(map(int,m.groups()[2:]))
        if values[0]!=model[0]:
            raise RuntimeError('第 %d 拍原版与参考模型不吻合，请复核平台。'%(pos+1))
        if values[1:]!=model[1:]:
            raise RuntimeError('第 %d 拍注错行为不符合预期，请复核平台。'%(pos+1))
        trace.append(values)
    return dict(vectors=vectors,trace=trace,first=first_mismatch(trace),sample0=sample0,
                bins=metrics(project,vectors),transcript=text)


def simulate(case,rows,rtl):
    generated=bench(case,rows)
    lib=str(IV/'lib/x86_64-linux-gnu/ivl')
    if (IV/'bin/iverilog').is_file():
        compiler=[str(IV/'bin/iverilog'),'-B',lib]
        runtime=[str(IV/'bin/vvp'),'-M',lib]
    else:
        compiler=['/usr/bin/iverilog']
        runtime=['/usr/bin/vvp']
    with tempfile.TemporaryDirectory(prefix='ic-stim-') as tmp:
        path=Path(tmp)
        (path/'design.sv').write_text(rtl,encoding='utf-8')
        (path/'test.sv').write_text(generated,encoding='ascii')

        def execute(command):
            process=subprocess.run(command,cwd=tmp,stdin=subprocess.DEVNULL,env={'LANG':'C','PATH':'/usr/bin:/bin','HOME':tmp},
                                   text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=12)
            if process.returncode:
                raise RuntimeError('本地仿真器运行失败。\n'+process.stdout[-600:])
            return process.stdout

        version=execute(compiler+['-V']).splitlines()[0]
        if not version.startswith('Icarus Verilog version 11.0 '):
            raise RuntimeError('请配置 Icarus Verilog 11.0。')
        compile_log=execute(compiler+['-g2012','-Wall','-s','stimulus_tb','-o','sim','design.sv','test.sv'])
        if compile_log.strip():
            raise RuntimeError('编译有额外诊断，请核对环境。\n'+compile_log[:600])
        text=execute(runtime+['sim'])
        if re.search('(?im)^(error|fatal|warning):',text):
            raise RuntimeError('仿真中有异常诊断。')
        result=parse(case,rows,text)
        vcd=(path/'trace.vcd').read_text('ascii')
        if '$enddefinitions' not in vcd or not all(x in vcd for x in ('baseline','fault_a','fault_b','fault_c')):
            raise RuntimeError('仿真波形缺失。')
        result.update(tool=version, vcd=vcd, tb=generated)
        check_vcd(case,result)
        return result


def run_local(plan):
    case,rows=validate(plan)
    project=case['project']
    rtl,commit,sha=design(project)
    result=simulate(case,rows,rtl)
    result.update(id=case['id'],project=project,commit=commit,sha=sha,
                  simulatedAt=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  signature=hashlib.sha256((rtl+result['tb']).encode('utf-8')).hexdigest())
    reduced=reduce_rows(project,rows,result['first'])
    if reduced and len(reduced['keep'])<len(rows):
        shorter=[rows[i-1] for i in reduced['keep']]
        replay=simulate(case,shorter,rtl)
        if list(map(bool,replay['first']))!=list(map(bool,result['first'])):
            raise RuntimeError('缩短后 RTL 实测的故障集合发生了变化。')
        reduced['replay']=replay
    result['reduced']=reduced
    return result


def run(plan):
    validate(plan)
    if os.name!='nt':
        return run_local(plan)
    child=subprocess.run(['wsl.exe','-d','Ubuntu-20.04','-e','/usr/bin/python3','-B','run.py','--worker'],
                         input=json.dumps(plan).encode('ascii'),stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE,cwd=HERE,timeout=45)
    if child.returncode:
        raise RuntimeError('请检查 WSL Ubuntu-20.04 和 Icarus 11.0 的安装。')
    result=json.loads(child.stdout.decode('utf-8'))
    if 'error' in result:
        raise RuntimeError(result['error'])
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--plan',type=Path,help='Use an exported JSON plan. Defaults to stdin.')
    parser.add_argument('--vcd',type=Path,help='Save the measured waveform to a new file.')
    args=parser.parse_args()
    try:
        request=json.loads(args.plan.read_text('utf-8-sig')) if args.plan else json.load(sys.stdin)
        result=run(request)
        if args.worker:
            print(json.dumps(result))
            return
        print(result['tool'],result['commit'])
        print(result['transcript'],end='')
        print('FIRST',result['first'])
        if result['reduced']:
            print('KEEP',result['reduced']['keep'])
            if 'replay' in result['reduced']:
                print(result['reduced']['replay']['transcript'],end='')
        print('PASS',result['id'],'samples verified | detected',sum(map(bool,result['first'])),'of 3')
        if args.vcd:
            with args.vcd.open('x',encoding='ascii',newline='\n') as f:
                f.write(result['vcd'])
    except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as error:
        if args.worker:
            print(json.dumps({'error':str(error)}))
        else:
            raise SystemExit(str(error)) from error


if __name__=='__main__':
    main()
