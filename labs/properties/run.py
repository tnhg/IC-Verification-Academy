"""Compile the two pinned RTL variants with one restricted, student-written assertion."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
LABS=HERE.parent
TOOLS='Vivado XSim 2023.2'
MUTANT={
    'router2':('packet_router','fault_router','sim/packet_router.sv'),
    'rle':('trace_rle32','fault_rle32','rtl/trace_rle32.sv')
}
def digest(b):
    return hashlib.sha256(b.encode('utf8') if isinstance(b,str) else b).hexdigest()


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def sources(case, expression):
    project=case['project']
    name,alt,path=MUTANT[project]
    base=LABS/project
    vendor=base/'vendor'/project
    version=json.loads((base/'source.json').read_bytes())
    for file in (path,'LICENSE'):
        check(digest((vendor/file).read_bytes())==version['files'][file],'项目源文件或许可摘要不符。')
    rtl=(vendor/path).read_text('utf8')
    license_text=(vendor/'LICENSE').read_text('utf8')
    router=project=='router2'
    if router:
        old='(~out_valid) | out_ready;'
        new='(~out_valid) | {2{|out_ready}};'
    else:
        old='if(s_valid && !s_ready) state <= EMIT;'
        action="if(run_count == 8'hff) run_last <= s_last;" if case['id']=='flush-run' else "input_samples <= input_samples + 1'b1;"
        new='if(s_valid && !s_ready) begin state <= EMIT; '+action+' end'
    check(rtl.count(old)==1 and rtl.count('module '+name)==1,'故障位置无法唯一定位。')
    variant=rtl.replace('module '+name,'module '+alt).replace(old,new)
    template=(HERE/('router.sv' if router else 'stream.sv')).read_text('utf8')
    reset='rst' if router else '!rst_n'
    stmt=f'@(posedge clk) disable iff (!active || {reset}) {expression}'
    report=('  ap_student: assert property ('+stmt+')\n'
            '    $display("HIT tick=%0d ns=%0d",tick,$time);\n'
            '  else\n'
            '    $display("FAIL tick=%0d ns=%0d",tick,$time);')
    tb=template.replace('  // ASSERTION',report)
    about='// '+version['repo']+' @ '+version['commit']+'\n'
    notes='// Original RTL follows. The second module is renamed and intentionally modified for training.\n'
    full=('`timescale 1ns/1ps\n'+about+tb+'\n'+notes+rtl+
          '\n// Modified copy. Run xsim with -testplusarg FAULT to select it.\n'+variant+
          '\n// Upstream license\n'+'\n'.join('// '+s for s in license_text.splitlines())+'\n')
    return dict(source=full,statement=stmt,sha=digest(full),commit=version['commit'],repo=version['repo'],
                file=path,original=old,replacement=new,
                propertyLine=next(j for j,s in enumerate(full.splitlines(),1) if 'ap_student:' in s),
                finishLine=next(j for j,s in enumerate(full.splitlines(),1) if '$finish;' in s))


def commands():
    return [['xvlog','-sv','work.sv'],['xelab','-timescale','1ns/1ps','-mt','off','lesson','-s','sim'],
            ['xsim','sim','-sv_seed','1','-runall'],['xsim','sim','-sv_seed','1','-testplusarg','FAULT','-runall']]


def launch(result):
    env=os.environ.copy()
    env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    records=[f"LAB {result['id']} SHA256 {result['sha']}"]
    with tempfile.TemporaryDirectory(prefix='ic-sva-') as tmp:
        (Path(tmp)/'work.sv').write_bytes(result['source'].encode('utf8'))
        for command in commands():
            tool=shutil.which(command[0])
            if not tool:
                raise RuntimeError('未找到 '+command[0]+'。可预览或读取已保存的实测。')
            p=subprocess.run([tool,*command[1:]],cwd=tmp,env=env,timeout=90,stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            out=p.stdout.decode('utf-8','backslashreplace').replace('\r','')
            out=out.replace(Path(tmp).as_posix()+'/','').replace(str(Path(tmp))+'\\','')
            out=re.sub(r'(?m)^Running: .+?[/\\]xelab\.exe ', 'Running: xelab ',out)
            if p.returncode:
                raise RuntimeError('未完成 '+command[0]+'。请确认仿真工具版本。\n'+out[-1700:])
            records+=['$ '+' '.join(command),out.rstrip(),'EXIT 0']
    return '\n'.join(records)+'\n'


if __package__:
    from .rules import Parser, compare
else:
    from rules import Parser, compare

CASES={item['id']:item for item in json.loads((HERE/'cases.json').read_bytes())}


def catalog():
    return list(CASES.values())


def sample_time(t):
    return 15+10*t


def baseline(case,fault):
    """Independent checks against the Verilator / Icarus project timeline, including masked buses."""
    project=case['project']
    counter=case['id']=='idle-count'
    base=LABS/project
    path='logs/'+project+('.fault' if fault and not counter else '')+'.log'
    raw=(base/path).read_bytes()
    check(json.loads((base/'evidence.json').read_bytes())[path]==digest(raw),'基准项目日志摘要不同。')
    lines=[(n,s) for n,s in enumerate(raw.decode('utf8').splitlines(),1) if s.startswith('TRACE tick=')]
    router=project=='router2'
    length=(5 if fault else 12) if router else (258 if fault else 265)
    check(len(lines)==(265 if counter and fault else length),'项目采样数量不符。')
    rows=[]
    src=data=0
    for t,(ref,line) in enumerate(lines[:length]):
        # For the counter-only mutation the sole changed output before cutoff is the count at 257.
        if counter and fault and t==257:
            check('samples=255 runs=0' in line,'计数器基线不符。')
            line=line.replace('samples=255 runs=0','samples=256 runs=0')
            ref=None
        sig=dict(pair.split('=') for pair in line.split()[1:])
        check(int(sig['tick'])==t,'项目时间线不连续。')
        if router:
            valid=int(sig['ov'],2)&1
            ready=int(sig['or'],2)&1
            take=int(bool(int(sig['take'],2) & ~int(sig['dest'],2)))
            if valid:
                src=int(sig['src'],2)&1
                data=int(sig['o0'],16)
            pins=dict(valid=valid,ready=ready,take=take,src=src,data=data)
            wire=f'PINS valid={valid} ready={ready} take={take} src={src} data={data:04x}'
        else:
            pins={s:int(sig[s]) for s in ('sv','sr','sl','mv','mr','ml','mc','samples')}
            wire=''
        rows.append(dict(t=t,ns=sample_time(t),ref=ref,signals=pins,trace=line,wire=wire))
    return rows


def expected(case,rule,fault):
    rows=baseline(case,fault)
    starts=[]
    checks=[]
    pending=[]
    for start in range(1,len(rows)): # reset at tick 0, no other reset in these traces
        at=rows[start]['signals']
        if not rule.trigger.fn(at):
            continue
        starts.append(start)
        end=start+rule.delay
        if end==len(rows):
            pending.append(start)
            continue
        due=dict(rows[end]['signals'])
        for field in case['history']:
            due['eq_'+field]=int(due[field]==at[field])
        checks.append(dict(start=start,end=end,passed=bool(rule.check.fn(due))))
    return dict(fault=fault,rows=rows,starts=starts,pending=pending,checks=checks,
                fails=[item['end'] for item in checks if not item['passed']])


def preview(req):
    if type(req) is not dict or set(req)!={'id','code'} or type(req.get('id')) is not str or req['id'] not in CASES:
        raise ValueError('请提交题号与一条断言。')
    case=CASES[req['id']]
    rule=Parser(case,req['code']).parse()
    result=sources(case,rule.sv)
    pair=[expected(case,rule,mode) for mode in (False,True)]
    matrix=compare(case,rule)
    return dict(req,**result,mode='preview',expression=rule.sv,delay=rule.delay,pair=pair,
                matrix=matrix,tool=TOOLS,passed=False)


def verify(result,log):
    """Check every row, non-vacuous action and native XSim timestamp, including overlapping attempts."""
    lines=log.splitlines()
    check(lines and lines[0]==f"LAB {result['id']} SHA256 {digest(result['source'])}",'断言或源文件不匹配。')
    check(not re.search(r'^\s*(?:CRITICAL WARNING|WARNING|FATAL|ERROR):',log,re.I|re.M),'出现了工具告警或异常。')
    cmd=['$ '+' '.join(c) for c in commands()]
    check([s for s in lines if s.startswith(('$ ','EXIT'))]==[s for c in cmd for s in (c,'EXIT 0')]
          and lines[-1]=='EXIT 0','命令或退出状态不符。')
    bounds=[lines.index(c) for c in cmd]+[len(lines)]
    check('analyzing module lesson' in '\n'.join(lines[bounds[0]:bounds[1]]) and
          'Built simulation snapshot sim' in lines[bounds[1]:bounds[2]],'缺少编译或展开记录。')
    check(log.count('xsim v2023.2')==2 and log.count('Exiting xsim at')==2,'仿真工具版本或运行次数不符。')
    used=[]
    for n,run in enumerate(result['pair']):
        left,right=bounds[2+n:4+n]
        raw=lines[left:right]
        tag='# xsim {sim} '+('-testplusarg FAULT ' if n else '')+'-autoloadwcfg -runall -sv_seed 1'
        check(raw.count(tag)==1 and raw.count('run -all')==1 and raw.index(tag)<raw.index('run -all') and
              raw.count('exit')==1 and raw[-2].startswith('INFO: [Common 17-206] Exiting xsim at '),'启动参数或结束记录错误。')
        at=left+raw.index('run -all')+1
        end=left+raw.index('exit')
        stream=[(i+1,lines[i]) for i in range(at,end) if lines[i].strip()]
        visited=0
        def consume(s):
            nonlocal visited
            check(visited<len(stream) and stream[visited][1]==s,'原始采样、断言动作或起止时间不符，期望 '+s[:120])
            i=stream[visited][0]
            used.append(i)
            visited+=1
            return i
        consume('BEGIN fault='+str(n))
        actions={a['end']:a for a in run['checks']}
        for row in run['rows']:
            t=row['t']
            row['line']=consume(row['trace'])
            if row['wire']:
                consume(row['wire'])
            if t in actions:
                a=actions[t]
                stamp=f"Time: {sample_time(t)} ns Started: {sample_time(a['start'])} ns Scope: /lesson File: work.sv Line:{result['propertyLine']}"
                a['stamp']=consume(stamp)
                action='HIT' if a['passed'] else 'FAIL'
                a['line']=consume(f'{action} tick={t} ns={sample_time(t)}')
        ticks=len(run['rows'])
        consume(f'END ticks={ticks}')
        consume(f'$finish called at time : {sample_time(ticks-1)+1} ns : File "work.sv" Line {result["finishLine"]}')
        check(visited==len(stream),'结束时仍有未核对的日志。')
    check(used==[i for i,l in enumerate(lines,1) if l.startswith(('BEGIN ','END ','TRACE ','PINS ','Time:','HIT ','FAIL ','$finish'))],
          '存在额外记录。')
    case=CASES[result['id']]
    good,bad=result['pair']
    catches=[(a['start'],a['end']) for a in bad['checks'] if not a['passed']]
    observed=bool(good['checks'] and not good['fails'] and catches==[(case['first'],case['last'])])
    return dict(result,mode='live',log=log,observed=observed,
                passed=observed and not result['matrix']['different'])


def archive(req):
    if type(req) is not dict or set(req)!={'id','kind'} or type(req['id']) is not str or req['id'] not in CASES or req['kind'] not in ('starter','reference'):
        raise ValueError('请选择本题的起始或参考记录。')
    name,kind=req['id'],req['kind']
    result=preview(dict(id=name,code=CASES[name][kind]))
    filename=name+'-'+kind+'.log'
    raw=(HERE/'logs'/filename).read_bytes()
    check(json.loads((HERE/'evidence.json').read_bytes())[filename]==digest(raw),'归档校验失败。')
    return dict(verify(result,raw.decode('utf8')),mode=kind)


def judge(req):
    r=preview(req)
    return verify(r,launch(r))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('id',choices=['all',*CASES])
    p.add_argument('--record',action='store_true')
    args=p.parse_args()
    if args.record and args.id!='all':
        p.error('Only a complete run can regenerate the archive.')
    logs={}
    for name in CASES if args.id=='all' else [args.id]:
        for kind in ['starter','reference']:
            r=judge(dict(id=name,code=CASES[name][kind]))
            check(r['passed']==(kind=='reference'),'判定有误。')
            logs[name+'-'+kind+'.log']=r['log']
            print('PASS',name,kind,r['matrix']['different'],'differences, normal/fault failures',
                  *[run['fails'] for run in r['pair']],flush=True)
    if args.record:
        (HERE/'logs').mkdir(exist_ok=True)
        for key,log in logs.items():
            (HERE/'logs'/key).write_bytes(log.encode())
        (HERE/'evidence.json').write_bytes((json.dumps({k:digest(v) for k,v in logs.items()},indent=2)+'\n').encode())


if __name__=='__main__':
    main()
