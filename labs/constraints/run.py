"""Compare allowed finite sets, then cross-check the set and sampled inputs with XSim."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

if __package__:
    from .language import Parser
else:
    from language import Parser

HERE=Path(__file__).resolve().parent
CASES={c['id']:c for c in json.loads((HERE/'cases.json').read_bytes())}
SAMPLES=16
DEFAULT_SEED=7
TOOL="XSim 2023.2"
# Specification is independent of the reference constraint text.
TARGET={
    'addr-set': lambda addr: addr in (16,20,24,28),
    'byte-range': lambda addr,len,wr: len in (range(1,3) if wr else range(1,5)) and addr+len-1<=15,
    'timer-mask': lambda reg_id,wr,strb: strb==0 if not wr else
        (strb in range(1,16) if reg_id==0 else reg_id in (2,3) and strb==1),
    'fifo-legal': lambda used,rd,wr: used<=4 and bool(rd or wr) and rd<=used and wr<=4-used
}


def digest(raw):
    return hashlib.sha256(raw.encode('utf8')).hexdigest()


def catalog():
    return [dict(c,week=c['week'],total=1<<sum(c['fields'].values()),seed=DEFAULT_SEED,samples=SAMPLES)
            for c in CASES.values()]


def unpack(fields,k):
    d={}
    for name,w in reversed(list(fields.items())):
        d[name]=k % (1<<w)
        k >>= w
    return {f:d[f] for f in fields}


def assemble(case,terms,seed):
    fields=case['fields']
    total=1<<sum(fields.values())
    decl='\n'.join(f"    rand bit [{w-1}:0] {key};" if w>1 else f"    rand bit {key};"
                   for key,w in fields.items())
    rules='\n'.join('      '+term.sv+';' for _,term in terms)
    expr=' &&\n             '.join(term.plain for _,term in terms)
    keys='{'+', '.join(fields)+'}'
    values='{'+', '.join('item.'+f for f in fields)+'}'
    return f"""// {case['id']} | XSim 2023.2 | xsim sim -sv_seed {seed} -runall
module classroom;
  class request;
{decl}
    constraint student {{
{rules}
    }}
    // Evaluate each packed vector without invoking the randomizer.
    function bit accepts();
      return {expr};
    endfunction
  endclass
  request item;
  bit [{total-1}:0] allowed, seen;
  int i, k, picked;
  bit ok;
  initial begin
    item = new();
    for (i=0; i<{total}; i=i+1) begin
      {values} = i;
      allowed[i] = item.accepts();
    end
    $display("DOMAIN bits=%b", allowed);
    for (i=1; i<={SAMPLES}; i=i+1) begin
      ok = item.randomize();
      if (!ok) begin
        $display("MISS n=%0d ok=0", i);
        break;
      end
      k = {values};
      if (!allowed[k]) $fatal(1,"UNEXPECTED_SAMPLE");
      $display("DRAW n=%0d key=%0d", i,k);
      seen[k] = 1;
    end
    // One targeted supplement, separate from the random sample count.
    picked = -1;
    for (i=0; i<{total}; i=i+1)
      if (picked<0 && allowed[i] && !seen[i]) picked = i;
    if (ok && picked>=0) begin
      ok = item.randomize() with {{ {keys} == local::picked; }};
      if (!ok) $fatal(1,"UNEXPECTED_MISS");
      k = {values};
      if (k!=picked) $fatal(1,"WRONG_TARGET");
      $display("TARGET key=%0d",k);
    end
    $display("END domain=%0d unique=%0d", $countones(allowed), $countones(seen));
    $finish;
  end
endmodule
"""


def preview(req):
    if (type(req) is not dict or set(req)-{'pick'}!={'id','code','seed'} or type(req['id']) is not str or
            req['id'] not in CASES or type(req['seed']) is not int or not 1<=req['seed']<=999999):
        raise ValueError('请选择已有题目，种子填写 1 至 999999 的整数。')
    case=CASES[req['id']]
    fields=case['fields']
    terms=Parser(fields,req['code']).parse()
    size=1<<sum(fields.values())
    target=[]
    rejects=[]
    for k in range(size):
        row=unpack(fields,k)
        if TARGET[case['id']](**row):
            target.append(k)
        rejects.append([j for j,(_,term) in enumerate(terms) if not term.test(row)])
    allowed=[i for i,r in enumerate(rejects) if not r]
    missing=sorted(set(target)-set(allowed))
    extra=sorted(set(allowed)-set(target))
    conflict=[]
    if not allowed:
        # Delete one constraint at a time until removing any remaining term would permit a value.
        core=set(range(len(terms)))
        for j in range(len(terms)):
            if all((core-{j}).intersection(row) for row in rejects):
                core.remove(j)
        conflict=sorted(core)
    explain=[dict(line=line,sv=t.sv+';',text=t.desc,excluded=sum(i in row for row in rejects))
             for i,(line,t) in enumerate(terms)]
    source=assemble(case,terms,req['seed'])
    if 'pick' in req:
        if type(req['pick']) is not int or req['pick'] not in allowed:
            raise ValueError("补测目标必须是一组当前规则允许的取值。")
        source=source.replace("    picked = -1;",f"    picked = {req['pick']};")
    return dict(req,source=source,sha=digest(source),size=size,target=target,allowed=allowed,
                missing=missing,extra=extra,conflict=conflict,terms=explain,rejects=rejects,
                exact=not missing and not extra,mode="preview")


def commands(seed):
    return [('xvlog','-sv','work.sv'),('xelab','-timescale','1ns/1ps','-mt','off','classroom','-s','sim'),
            ('xsim','sim','-sv_seed',str(seed),'-runall')]


def launch(result):
    env=os.environ.copy()
    env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    logs=[f"LAB {result['id']} SHA256 {result['sha']}"]
    with tempfile.TemporaryDirectory(prefix='ic-constraint-') as tmp:
        (Path(tmp)/'work.sv').write_bytes(result['source'].encode('ascii'))
        for command in commands(result['seed']):
            tool=shutil.which(command[0])
            if not tool:
                raise RuntimeError('未找到 '+command[0]+'。可先预览解集或阅读已存实验。')
            p=subprocess.run([tool,*command[1:]],cwd=tmp,env=env,timeout=90,stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            out=p.stdout.decode('utf-8','backslashreplace').replace('\r','')
            out=out.replace(Path(tmp).as_posix()+'/','').replace(str(Path(tmp))+'\\','')
            out=re.sub(r'(?m)^Running: .+?[/\\]xelab\.exe ', 'Running: xelab ',out)
            if p.returncode:
                raise RuntimeError('XSim 未完成 '+command[0]+'。请核对表达式或工具版本。\n'+out[-1100:])
            logs+=['$ '+' '.join(command),out.rstrip(),f'EXIT {p.returncode}']
    return '\n'.join(logs)+'\n'


def example(name,kind):
    return preview(dict(id=name,code=CASES[name][kind],seed=DEFAULT_SEED))

def require(ok,why):
    if not ok:
        raise RuntimeError("没有采信本次仿真。"+why)


def verify(result,log):
    seed=result['seed']
    body=result['source']
    lines=log.splitlines()
    require(bool(lines) and lines[0]==f"LAB {result['id']} SHA256 {digest(body)}","源码与日志不一致。")
    require([s for s in lines if s.startswith(('$ ','EXIT '))]==
            [r for cmd in commands(seed) for r in ['$ '+' '.join(cmd),'EXIT 0']],"命令或退出码不符。")
    start=next(i for i,s in enumerate(body.splitlines(),1) if 'ok = item.randomize();' in s)
    end=next(i for i,s in enumerate(body.splitlines(),1) if '$finish;' in s)
    finish=f'$finish called at time : 0 fs : File "work.sv" Line {end}'
    flags=['analyzing module classroom','Built simulation snapshot sim','xsim v2023.2',
           f'# xsim {{sim}} -autoloadwcfg -runall -sv_seed {seed}\n','\nrun -all\n',finish,'Exiting xsim at']
    require(all(log.count(f)==1 for f in flags) and [log.index(f) for f in flags]==sorted(log.index(f) for f in flags),
            '缺少编译、种子或正常结束证据。')
    require(lines[-1]=='EXIT 0' and lines.count(finish)==1 and log.count('$finish called')==1,'仿真没有完整结束。')
    allowed=set(result['allowed'])
    warnings=[s for s in lines if re.match(r'^(?:CRITICAL WARNING|WARNING|FATAL|ERROR):',s,re.I)]
    expected_warning=f'WARNING: File: work.sv Line: {start} : randomize failed to meet constraint.'
    require(warnings==([] if allowed else [expected_warning]),'求解器报告与解集不符，检查工具或改写约束。')
    i=lines.index('run -all')+1
    tail=lines[i:lines.index(finish)]
    actual=[s for s in lines if s.startswith(('DOMAIN','DRAW','MISS','END ','TARGET'))]
    require(actual==[s for s in tail if s!=expected_warning],"仿真记录缺失或顺序异常。")
    bits=''.join('1' if n in allowed else '0' for n in reversed(range(result['size'])))
    require(tail and tail[0]=='DOMAIN bits='+bits,'逐个向量的 SV 条件结果与 Python 枚举不同。')
    seen=set()
    draws=[]
    if not allowed:
        require(tail[1:]==[expected_warning,'MISS n=1 ok=0','END domain=0 unique=0'],'无解后不能继续发出请求。')
    else:
        require(len(tail)>=SAMPLES+2,'未完整采样。')
        for n,line in enumerate(tail[1:SAMPLES+1],1):
            m=re.fullmatch(r'DRAW n=(\d{1,2}) key=(\d{1,3})',line)
            require(m and m[1]==str(n) and int(m[2]) in allowed,'样本越界或编号不连续。')
            k=int(m[2])
            draws.append(dict(n=n,key=k,line=i+n+1,repeat=k in seen))
            seen.add(k)
    unseen=sorted(allowed-seen)
    picked=result.get('pick')
    if picked is None:
        picked=unseen[0] if unseen else None
    if allowed:
        target=[] if picked is None else [f'TARGET key={picked}']
        require(tail[1+SAMPLES:]==target+[f'END domain={len(allowed)} unique={len(seen)}'],'补测、解集或去重计数不一致。')
    return dict(result,log=log,mode='live',draws=draws,seen=sorted(seen),unseen=unseen,
                supplement=picked,after=[k for k in unseen if k!=picked],tool=TOOL,
                passed=bool(result['exact'] and len(draws)==SAMPLES),
                stamp=next(s.split("Exiting xsim at ")[1].rstrip('.') for s in lines if "Exiting xsim at " in s))


def judge(req):
    result=preview(req)
    return verify(result,launch(result))


def archive(req):
    if (type(req) is not dict or set(req)!={'id','kind'} or type(req['id']) is not str
            or req['id'] not in CASES or req['kind'] not in ('starter','reference')):
        raise ValueError('请选择本题的起始或参考记录。')
    r=example(req['id'],req['kind'])
    path=f"{req['id']}-{req['kind']}.log"
    original=(HERE/'logs'/path).read_text(encoding='utf8')
    manifest=json.loads((HERE/'evidence.json').read_bytes())
    require(digest(original)==manifest[path],"归档摘要不符。")
    return dict(verify(r,original),mode=req['kind'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('id',choices=['all',*CASES])
    parser.add_argument('--record',action='store_true')
    args=parser.parse_args()
    if args.record and args.id!='all':
        parser.error("Use all --record to regenerate the evidence set.")
    files={}
    for name in CASES if args.id=='all' else [args.id]:
        for kind in ['starter','reference']:
            result=example(name,kind)
            log=launch(result)
            r=verify(result,log)
            require(r['passed']==(kind=='reference'),"参考与错例结论不符。")
            print("PASS",name,kind,"allowed",len(r['allowed']),"draws",len(r['draws']),"distinct",len(r['seen']),"target",r['supplement'],flush=True)
            files[f"{name}-{kind}.log"]=log
    if args.record:
        store(files)


def store(files):
    (HERE/'logs').mkdir(exist_ok=True)
    for name,log in files.items():
        (HERE/'logs'/name).write_bytes(log.encode('utf8'))
    sums={n:digest(raw) for n,raw in sorted(files.items())}
    (HERE/'evidence.json').write_bytes((json.dumps(sums,indent=2)+'\n').encode())


if __name__=='__main__':
    main()
