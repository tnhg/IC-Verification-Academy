"""Build real SystemVerilog cross coverage from checked finite choices."""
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
CASES={c['id']:c for c in json.loads((HERE/'cases.json').read_bytes())}
DIGESTS=json.loads((HERE/'sources.json').read_bytes())
EXTRAS=['close-r0','close-r2','close-r4','close-r8','close-w0','close-w3','close-w4']
TRACES=re.compile(r'BRIDGE_TRACE n=(\d+) write=([01]) addr=([a-f0-9]{8}) wait=([0-8]) err=([01])')
SIGNALS={'sel':'psel','en':'penable','ready':'pready','ok':'!pslverr'}
EXCLUDE={0:('rd','empty_q'),2:('rd','full_q'),3:('push','empty_q'),5:('push','full_q')}
FIXED='132232231111'
CMD=(('xvlog','-sv','cover.sv'),('xelab','-timescale','1ns/1ps','-mt','off','explore','-s','sim'),
     ('xsim','sim','-sv_seed','1','-runall'))


def require(ok,msg='数据与本题的测试计划不相符。'):
    if not ok:raise ValueError(msg)


def digest(raw):
    return hashlib.sha256(raw if isinstance(raw,bytes) else raw.encode('utf8')).hexdigest()


def read(path):
    raw=(LABS/path).read_bytes()
    require(digest(raw)==DIGESTS[path],'原始文件摘要不符，无法提供这组记录。')
    return raw.decode('utf8')


def catalog():
    return [dict(c,extras=EXTRAS if c['id']=='bin-waits' else []) for c in CASES.values()]


def validate(data,field='settings'):
    require(type(data) is dict and set(data)=={'id',field} and type(data['id']) is str and data['id'] in CASES)
    c=CASES[data['id']]
    obj=data[field]
    if field=='kind':
        require(obj in ('starter','reference'))
        obj=c[obj]
    require(type(obj) is dict and set(obj)==set(c['starter']))
    for k,v in obj.items():
        require(type(v) is type(c['starter'][k]))
        if k in ('gate','omit','more'):
            permitted={'gate':SIGNALS,'omit':EXCLUDE,'more':EXTRAS}[k]
            require(len(v)<=len(permitted) and all(type(x) is (int if k=='omit' else str) and x in permitted for x in v))
            require(len(set(v))==len(v))
        if k=='cut':require(v in (1,2,3,4,5,6,7))
        if k=='least':require(v in (1,2,3))
        if k=='steps':require(re.fullmatch('[0123]{12}',v),'需要 12 拍读写选择。')
    return c,{k:sorted(v) if type(v) is list else v for k,v in obj.items()}


def transfer_rows(path):
    lines=read(path).splitlines()
    out=[]
    for n,line in enumerate(lines,1):
        if not line.startswith('BRIDGE_TRACE'):continue
        t=TRACES.fullmatch(line)
        require(t and int(t[1])==len(out)+1 and int(t[3],16)%4==0)
        out.append(dict(wr=int(t[2]),err=int(t[5]),wait=int(t[4]),addr=t[3],raw=line,line=n,path='labs/'+path))
    require(len(out)==(34 if path.startswith('uvm/') else 1))
    return out


def phases():
    # Pin the testbench too. Its initial idle values supply the fields not printed on SETUP and WAIT.
    read('closure/tb.sv')
    out=[]
    for name in ('close-r4','close-w0'):
        path='closure/logs/'+name+'.log'
        tr=transfer_rows(path)[0]
        rows=[]
        for n,s in enumerate(read(path).splitlines(),1):
            if not s.startswith(('SETUP ','WAIT ','COMPLETE ')):continue
            tag,ns,*_=s.split()
            require(ns=='ns='+str(135+10*len(rows)))
            rows.append(dict(tag=tag,ns=int(ns[3:]),name=name,raw=s,line=n,path='labs/'+path,
                             wr=tr['wr'],sel=1,en=int(tag!='SETUP'),ready=int(tag!='WAIT'),err=int(tag=='COMPLETE')))
        require([r['tag'] for r in rows]==['SETUP']+['WAIT']*tr['wait']+['COMPLETE'] and tr['err']==1)
        out.extend(rows)
    return out


def gate_experiment(s):
    expr=' && '.join(v for k,v in SIGNALS.items() if k in s['gate']) or "1'b1"
    rows=phases()
    for r in rows:
        r['pick']=int(all((not r['err'] if k=='ok' else r[k]) for k in s['gate']))
        r['want']=int(r['tag']=='COMPLETE')
        r['key']=r['wr']*2+r['err']
        r['goal']=r['key']
    calls='\n'.join("    observe(%d,%d,%d,%d,%d,%d);"%(j,r['wr'],r['sel'],r['en'],r['ready'],r['err']) for j,r in enumerate(rows,1))
    model=f"""  bit psel, penable, pready, pslverr;
  covergroup transactions;
    op: coverpoint wr;
    response: coverpoint pslverr;
    pairs: cross op, response;
  endgroup
  transactions cov;
  function automatic bit complete_now();
    return {expr};
  endfunction"""
    body="""  task automatic observe(input int i, input bit w,s,e,r,b);
    int k;
    wr=w; psel=s; penable=e; pready=r; pslverr=b;
    k=2*wr+pslverr;
    if (complete_now()) cov.sample();
    note(i,k,complete_now(),cov.pairs.get_inst_coverage());
  endtask"""
    probes=[]
    for v in range(16):
        a,b,d,e=[(v>>j)&1 for j in (3,2,1,0)]
        flags=dict(sel=a,en=b,ready=d,ok=1-e)
        probes.append(int(all(flags[k] for k in s['gate'])))
    init="""    for (int i=0;i<16;i++) begin
      {psel,penable,pready,pslverr}=i[3:0];
      $display("GATE n=%0d yes=%0d",{psel,penable,pready,pslverr},complete_now());
    end
"""+calls
    errors=[dict(bits=f'{i:04b}',got=y,want=int(i>=14)) for i,y in enumerate(probes) if y!=(i>=14)]
    return dict(rows=rows,model=model,body=body,init=init,probes=probes,errors=errors)


def wait_experiment(s):
    rows=transfer_rows('uvm/logs/bridge.log')
    for i,r in enumerate(rows,1):r['name']=f'基线 {i}'
    for name in s['more']:
        row=transfer_rows('closure/logs/'+name+'.log')[0]
        require(row['err']==1 and row['wr']==int('-w' in name) and row['wait']==int(name[-1]))
        rows.append(dict(row,name=name))
    cut=s['cut']
    for r in rows:
        w=r['wait']
        offset=6*r['wr']+3*r['err']
        r.update(pick=1,want=1,key=offset+(0 if w==0 else 1 if w<=cut else 2),
                 goal=offset+(0 if w==0 else 1 if w<=3 else 2))
    model=f"""  bit err;
  bit [3:0] waits;
  covergroup transactions;
    op: coverpoint wr;
    response: coverpoint err;
    delay_cp: coverpoint waits {{
      bins nowait={{0}};
      bins brief={{[1:{cut}]}};
      bins extended={{[{cut+1}:8]}};
    }}
    pairs: cross op, response, delay_cp;
  endgroup
  transactions cov;"""
    body=f"""  task automatic observe(input int i, input bit w,b, input int d);
    int k;
    wr=w; err=b; waits=d;
    k=6*wr+3*err+(waits==0 ? 0 : waits<={cut} ? 1 : 2);
    cov.sample();
    note(i,k,1,cov.pairs.get_inst_coverage());
  endtask"""
    init='\n'.join("    observe(%d,%d,%d,%d);"%(j,r['wr'],r['err'],r['wait']) for j,r in enumerate(rows,1))
    return dict(rows=rows,model=model,body=body,init=init)


def fifo_experiment(s):
    steps=s.get('steps',FIXED)
    queue=[]
    rows=[]
    dout=0
    for num,cmd in enumerate(steps,1):
        rd,wr=int(cmd)&1,int(cmd)>>1
        start=len(queue)
        push,pop=int(wr and start<4),int(rd and start>0)
        if pop:dout=queue.pop(0)
        if push:queue.append(num)
        end=len(queue)
        for op,(request,ok) in enumerate([(rd,pop),(wr,push)]):
            value=start if s.get('before',True) else end
            rows.append(dict(t=num,wr=op,rdReq=rd,wrReq=wr,request=request,ok=ok,push=push,pop=pop,
                             pre=start,post=end,dout=dout,pick=ok if s.get('accepted',True) else request,
                             want=ok,key=3*op+(0 if value==0 else 2 if value==4 else 1),
                             goal=3*op+(0 if start==0 else 2 if start==4 else 1)))
    excludes=[]
    for k in s.get('omit',[0,5]):
        a,b=EXCLUDE[k]
        excludes.append(f"      ignore_bins skip_{k} = binsof(op.{a}) && binsof(depth.{b});")
    model="""  bit [2:0] used;
  covergroup transactions;
    op: coverpoint wr { bins rd={0}; bins push={1}; }
    depth: coverpoint used {
      bins empty_q={0}; bins middle={[1:3]}; bins full_q={4};
    }
    pairs: cross op, depth {
      option.at_least = """+str(s.get('least',1))+";\n"+'\n'.join(excludes)+"""
    }
  endgroup
  transactions cov;"""
    body="""  logic clk=0, rst_n=0, wr_en=0, rd_en=0;
  logic [7:0] wr_data=0;
  wire [7:0] rd_data;
  wire [2:0] count;
  wire full,empty;
  sync_fifo #(.DATA_W(8),.DEPTH(4)) dut(.*);
  always #5 clk = !clk;

  task automatic record_op(input int i, input bit which, take, input logic [2:0] level);
    int k;
    used=level; wr=which;
    k=3*wr+(used==0 ? 0 : used==4 ? 2 : 1);
    if (take) cov.sample();
    note(i,k,take,cov.pairs.get_inst_coverage());
  endtask
  task automatic step(input int i, input bit w,r);
    logic [2:0] prior;
    bit push,pop;
    @(negedge clk);
    rst_n=1; wr_en=w; rd_en=r; wr_data=i;
    @(posedge clk);
    prior=count;
    if (full !== (prior==4) || empty !== (prior==0)) $fatal(1,"bad flags");
    push=wr_en && !full;
    pop=rd_en && !empty;
    #1;
    $display("FIFO t=%0d rd=%0d wr=%0d pre=%0d pop=%0d push=%0d post=%0d out=%0d",
             i,rd_en,wr_en,prior,pop,push,count,rd_data);
"""
    rd,wr=('pop','push') if s.get('accepted',True) else ('rd_en','wr_en')
    depth='prior' if s.get('before',True) else 'count'
    body+=f"""    record_op(2*i-1,0,{rd},{depth});
    record_op(2*i,1,{wr},{depth});
  endtask"""
    init="    @(posedge clk);\n"+'\n'.join(f"    step({j},{int(n)>>1},{int(n)&1});" for j,n in enumerate(steps,1))
    root='syncfifo/vendor/syncfifo/'
    origin=json.loads((LABS/'syncfifo/source.json').read_bytes())
    rtl=read(root+'rtl/sync_fifo.v')
    license_text=read(root+'LICENSE')
    extra='\n// '+origin['repo']+' @ '+origin['commit']+'\n'+rtl+'\n'+'\n'.join('// '+l for l in license_text.splitlines())+'\n'
    return dict(rows=rows,model=model,body=body,init=init,extra=extra)


def summary(c,s,exp):
    k=c['id']
    settings=c['reference']
    omit=s.get('omit',settings.get('omit',[]))
    if k=='bin-twice':omit=[0,5]
    threshold=s.get('least',1)
    n=len(c['cols'])*len(c['rows'])
    counts=[0]*n
    goal=[0]*n
    goal_omit=[0,5] if c['project']=='syncfifo' else []
    samples=0
    for i,r in enumerate(exp['rows'],1):
        if r['pick']:
            samples+=1
            if r['key'] not in omit:counts[r['key']]+=1
        if r['want'] and r['goal'] not in goal_omit:goal[r['goal']]+=1
        hits=sum(n>=threshold for n in counts)
        r.update(i=i,counts=counts.copy(),hits=hits,samples=samples,
                 diff=r['want']!=r['pick'] or bool(r['want'] and (r['key']!=r['goal'] or r['key'] in omit)))
    nleft=n-len(omit)
    issues=[]
    if k=='bin-gate' and exp['errors']:
        issues.append('检查所有 16 种信号组合后，有 '+str(len(exp['errors']))+' 种的采样决策不符合完成条件。')
    if k=='bin-space':
        if not s['accepted']:issues.append('被拒绝的请求也进入了采样器。即使忽略对应格子，采样时机仍不符合计划。')
        if not s['before']:issues.append('当前把操作分到了沿后占用量。请按读写实际发生前的状态分类。')
        if omit!=goal_omit:issues.append('合法组合和分母尚未对齐。分别从空、满状态试一次同拍读写。')
    if k=='bin-twice' and threshold!=2:issues.append('计划需要每格至少命中两次。降低门槛不能补上缺失的激励。')
    if k=='bin-waits':
        if s['cut']!=3:issues.append('等待 3 拍和 4 拍属于不同的区间，请检查分界。')
        if len(s['more'])>4:issues.append('补测超出四笔预算。比较命中的格子，找出重复的候选。')
    if k!='bin-gate' and hits<nleft:issues.append(f'还有 {nleft-hits} 格没有达到当前门槛。')
    exact=counts==goal and omit==goal_omit and not any(r['diff'] for r in exp['rows'])
    if not issues:require(exact)
    return dict(omit=omit,threshold=threshold,counts=counts,hits=hits,total=nleft,samples=samples,
                goal=goal,goalOmit=goal_omit,issues=issues,correct=not issues)


def preview(data):
    c,s=validate(data)
    k=c['id']
    exp={'bin-gate':gate_experiment,'bin-waits':wait_experiment}.get(k,fifo_experiment)(s)
    report=summary(c,s,exp)
    context=('// Source: pinned sync_fifo, DEPTH=4. Check source and license below.' if c['project']=='syncfifo'
             else '// Replay only: APB observations from independent bridge verification runs. No DUT in this replay.\n'
                  '// Bridge commit 7ce5eb190bba83329d91e0daaacbb96f9e9a0db6.')
    src=f"""`timescale 1ns/1ps
// {k}, XSim 2023.2
{context}
module explore;
  bit wr;
{exp['model']}
  task automatic note(input int i,k, input bit take, input real pct);
    $display("CHECK n=%0d key=%0d take=%0d pct=%0.6f",i,k,take,pct);
  endtask
{exp['body']}
  initial begin
    cov = new();
{exp['init']}
    $display("DONE pct=%0.6f",cov.pairs.get_inst_coverage());
    $finish;
  end
endmodule
"""+exp.get('extra','')
    return dict(id=k,settings=s,source=src,sha=digest(src),mode='preview',rows=exp['rows'],
                probes=exp.get('probes',[]),errors=exp.get('errors',[]),model=exp['model'],
                finishLine=src[:src.index('$finish;')].count('\n')+1,**report)


def execute(res):
    env=os.environ.copy()
    env.setdefault('PROCESSOR_ARCHITECTURE','AMD64')
    pieces=[f"EXPERIMENT {res['id']} SHA256 {res['sha']}"]
    with tempfile.TemporaryDirectory(prefix='ic-bins-') as tmp:
        (Path(tmp)/'cover.sv').write_bytes(res['source'].encode('utf8'))
        for tool,*args in CMD:
            exe=shutil.which(tool)
            if not exe:raise RuntimeError('未找到 '+tool+'。仍可推演或阅读实测归档。')
            proc=subprocess.run([exe,*args],cwd=tmp,env=env,timeout=100,stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            out=proc.stdout.decode('utf8','backslashreplace').replace('\r','')
            out=out.replace(Path(tmp).as_posix()+'/','').replace(str(Path(tmp))+'\\','')
            out=re.sub(r'(?m)^Running: .+?[/\\]xelab\.exe ','Running: xelab ',out)
            if proc.returncode:
                raise RuntimeError(tool+' 未完成。\n'+out[-1500:])
            pieces+=['$ '+' '.join([tool,*args]),out.rstrip(),'EXIT 0']
    return '\n'.join(pieces)+'\n'


def verify(res,log):
    lines=log.splitlines()
    ok=lambda flag:require(flag,'XSim 日志与预期的采样、交叉覆盖率或命令不符。')
    ok(lines[0]==f"EXPERIMENT {res['id']} SHA256 {res['sha']}")
    ok([l for l in lines if l.startswith(('$ ','EXIT'))]==[l for cmd in CMD for l in ('$ '+' '.join(cmd),'EXIT 0')])
    ok('Vivado Simulator v2023.2' in lines and '****** xsim v2023.2 (64-bit)' in lines)
    ok(not re.search(r'(?im)^\s*(?:error|fatal|critical warning)\b',log))
    ok(lines[-1]=='EXIT 0' and lines.count('run -all')==1)
    start=lines.index('run -all')+1
    end=lines.index('exit',start) if 'exit' in lines[start:] else None
    ok(end is not None)
    t=start
    def consume(raw):
        nonlocal t
        ok(t<end and lines[t]==raw)
        t+=1
        return t
    for k,y in enumerate(res['probes']):
        consume(f'GATE n={k} yes={y}')
    use_fifo=CASES[res['id']]['project']=='syncfifo'
    for r in res['rows']:
        if use_fifo and not r['wr']:
            r['fifoLine']=consume('FIFO t={t} rd={rdReq} wr={wrReq} pre={pre} pop={pop} push={push} post={post} out={dout}'.format(**r))
        elif use_fifo:r['fifoLine']=t-1
        pct=r['hits']*100/res['total']
        r['proof']=consume('CHECK n={i} key={key} take={pick} pct='.format(**r)+f'{pct:.6f}')
    consume(f'DONE pct={pct:.6f}')
    stamp='126 ns' if use_fifo else '0 fs'
    consume(f'$finish called at time : {stamp} : File "cover.sv" Line {res["finishLine"]}')
    ok(t==end and all(start<=i<end for i,l in enumerate(lines) if l.startswith(('GATE ','FIFO ','CHECK ','DONE ','$finish'))))
    return dict(res,mode='live',log=log,passed=res['correct'])


def judge(req):
    res=preview(req)
    return verify(res,execute(res))


def archive(req):
    c,s=validate(req,'kind')
    key=c['id']+'-'+req['kind']+'.log'
    raw=(HERE/'logs'/key).read_bytes()
    require(json.loads((HERE/'evidence.json').read_bytes())[key]==digest(raw),'实测归档与清单不符。')
    res=verify(preview(dict(id=c['id'],settings=s)),raw.decode('utf8'))
    return dict(res,mode=req['kind'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('case',choices=['all',*CASES])
    parser.add_argument('--record',action='store_true')
    a=parser.parse_args()
    require(not a.record or a.case=='all')
    logs={}
    for key,c in CASES.items():
        if a.case not in ('all',key):continue
        for kind in ('starter','reference'):
            res=judge(dict(id=key,settings=c[kind]))
            require(res['passed']==(kind=='reference'))
            print('PASS',key,kind,res['samples'],'samples',res['counts'],str(res['hits'])+'/'+str(res['total']),flush=True)
            logs[key+'-'+kind+'.log']=res['log'].encode('utf8')
    if a.record:
        (HERE/'logs').mkdir(exist_ok=True)
        for filename,raw in logs.items():(HERE/'logs'/filename).write_bytes(raw)
        (HERE/'evidence.json').write_bytes((json.dumps({k:digest(v) for k,v in logs.items()},indent=2)+'\n').encode())
