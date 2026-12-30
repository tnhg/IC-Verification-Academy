"""Validate APB3/SRAM samples, trial counters and mutant evidence with read-only Chrome.

python -B tests/apbsram_ui.py [--port N] [--shots DIR]
"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen

ROUTES=('project/apbsram','lesson/apbsram-counts','lesson/apbsram-mutations')
PINS={
    'apbsram.log':'0785ca3f47e18c2977a5346e66df90b108fd0431101a30e36fef2316b87f5b01',
    'apbsram.fault.log':'7bcece0e98dce4db6e062d1816b721aa2db58c5be5ae8236338afec9ce45c488',
    'trials.json':'cc542152f385c0489ff7db231d32825b5c38c740995c898cdecdc211445662a1',
    'mutants.json':'9fca125e49937b27802328d2b2c1694ffa12defed49b3fefc816e72e7e41298f'
}
COMMIT='912776f10e228f856ac2572d1f51f7df73307798'
MUTANT='X_read_op_writes_memory'
TOTALS=dict(checks=3430103,ops=77862,start_ok=78735,start_err_en=60452,start_err_busy=6337,
            ignored_busy=23914,setclr_done=1449,reset_busy=873,pslverr=59537,rdata_reads=13017)
SIGNATURE='RDATA_MISMATCH tick=47 read=2 expected=12345678 actual=deadbeef'


def parse_trace(raw,fault):
    samples=[(n,s) for n,s in enumerate(raw.splitlines(),1) if s.startswith('SRAM tick=')]
    assert len(samples)==48
    rows=[dict(item.split('=',1) for item in line.split()[1:]) for _,line in samples]
    assert [int(x['tick']) for x in rows]==list(range(48))
    assert [i for i,x in enumerate(rows) if x['start']=='1']==[12,21,33,42]
    assert [i for i,x in enumerate(rows) if x['finish']=='1']==[15,36,45]
    assert [i for i,x in enumerate(rows) if x['phase']=='RESET']==[0,23]
    assert sum(r['phase']=='ACCESS' for r in rows)==21
    assert all((r['ready'],r['err'])==('1','0') for r in rows)
    # The APB ACCESS is separate from the three-cycle internal operation.
    for i,r in enumerate(rows):
        if r['phase']=='ACCESS':
            assert rows[i-1]['phase']=='SETUP'
            assert all(rows[i-1][k]==r[k] for k in ('wr','addr','wdata'))
        assert r['cell']==('xxxxxxxx' if i<15 else 'deadbeef' if fault and i>=36 else '12345678')
        assert r['rdata']==('00000000' if i<36 else 'deadbeef' if fault and i>=45 else '12345678')
    assert (rows[2]['start'],rows[2]['en'],rows[2]['sticky_err'])==('0','1','1')
    assert (rows[14]['wdata'],rows[14]['held'])==('feedabcd','12345678')
    assert rows[22]['busy']=='1' and rows[23]['busy']=='0' and rows[23]['en']=='0'
    held=rows[36]
    assert [held[k] for k in ('wr','addr','wdata','mode','finish','busy','done')]==['1','04','00000002','0','1','0','1']
    reads=[(t,r['prdata']) for t,r in enumerate(rows)
           if r['phase']=='ACCESS' and r['addr']=='10' and r['wr']=='0']
    assert reads==[(38,'12345678'),(47,'deadbeef' if fault else '12345678')]
    assert ('\n'+SIGNATURE+'\n' in raw)==fault
    if fault:
        assert '1163 checks, 58 errors' in raw and 'RESULT: FAIL seed=1 checks=17109 errors=7' in raw
        assert raw.rstrip().endswith(SIGNATURE)
    else:
        assert 'SRAM_END clocks=48 apb=21 starts=4 completions=3 rdata_checks=2' in raw
    return samples,rows


def validate(files):
    for name,digest in PINS.items():
        assert sha256(files[name].encode()).hexdigest()==digest,name
    traces=[]
    fields=[]
    for fault,name in enumerate(('apbsram.log','apbsram.fault.log')):
        samples,parsed=parse_trace(files[name],fault)
        traces.append(samples)
        fields.append(parsed)
    diffs={}
    for t,(a,b) in enumerate(zip(*fields)):
        for k in a:
            if a[k]!=b[k]:
                diffs.setdefault(k,[]).append(t)
    assert diffs=={'cell':list(range(36,48)),'rdata':[45,46,47],'prdata':[46,47]}
    rows=json.loads(files['trials.json'])
    assert [r['seed'] for r in rows]==list(range(1,201))
    counts={'all':TOTALS}
    for row in rows:
        assert row['start_ok']==row['ops']+row['reset_busy']
        counts[str(row['seed'])]={k:row[k] for k in TOTALS}
    assert {k:sum(row[k] for row in rows) for k in TOTALS}==TOTALS
    assert [r['seed'] for r in rows if not r['reset_busy']]==[76]
    cases=json.loads(files['mutants.json'])
    muts={m['id']:m for m in cases}
    assert len(muts)==len(cases)==22 and MUTANT in muts
    for m in cases:
        assert m['file'] in ('apb_regs.sv','sram_ctrl.sv') and m['lines']
        for kind,seed in [('directed',0),('random',1)]:
            v=m[kind]
            assert v['seed']==seed and v['first'].startswith('FAIL: ')
            match=re.search(r'got ([\da-fA-FxX]+) expected ([\da-fA-FxX]+) \(t=\d+\)$',v['first'])
            assert match and match[1].lower()!=match[2].lower(),m['id']
    failures=[line for line in files['apbsram.fault.log'].splitlines() if line.startswith('FAIL: ')]
    assert len(failures)==65
    assert (failures[0],failures[58])==(muts[MUTANT]['directed']['first'],muts[MUTANT]['random']['first'])
    assert muts[MUTANT]['sha256'] in files['apbsram.fault.log']
    return traces,counts,muts


def fetch(base,db):
    project,=[p for p in db['projects'] if p['id']=='apbsram']
    assert project['commit']==COMMIT and project['passed']==2
    keys={item['path']:item['key'] for item in project['files']}
    paths={name:base+'api/text/'+keys['logs/'+name] for name in PINS}
    assert keys['logs/apbsram.log']==project['logKey']
    corpus={name:json.load(urlopen(url,timeout=25))['text'].replace('\r\n','\n') for name,url in paths.items()}
    for filename in ('probe.sv','vendor/apbsram/rtl/sram_ctrl.sv','vendor/apbsram/rtl/apb_regs.sv',
                     'vendor/apbsram/tb/apb_rand_tb.sv','vendor/apbsram/scripts/break_apb.sh'):
        text=json.load(urlopen(base+'api/text/'+keys[filename],timeout=25))['text']
        assert text.replace('\r\n','\n')==(ROOT/'labs/apbsram'/filename).read_text('utf8')
    return paths,corpus,validate(corpus)


class SRAM(Session):
    def get_node(self,name):
        return self.q('#apbsram'+name)

    def load(self,route,error=False):
        url=self.base+'#/'+route
        if self.p.url==url:
            self.p.reload()
        else:
            self.p.goto(url)
        self.ready(route)
        state='error' if error else 'ready'
        expect(self.get_node('Lab')).to_have_attribute('data-state',state,timeout=13000)
        self.layout()
        assert not self.errors,self.errors

    def layout(self):
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        bad=self.get_node('Lab').evaluate("""root=>[root,...root.querySelectorAll('*')].filter(
          e=>e.clientWidth>1&&e.scrollWidth>e.clientWidth+2&&!e.closest('pre')
          && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
        assert not bad,(self.w,bad)

    def shot_by(self,key,section):
        self.get_node(section).evaluate('e=>e.scrollIntoView({block:"center"})')
        self.shot(key)

    def check_sample(self,tick,mode):
        get=self.get_node
        root=get('Lab')
        expect(root).to_have_attribute('data-mode',mode)
        expect(root).to_have_attribute('data-tick',str(tick))
        assert get('Range').input_value()==str(tick) and get('Range').get_attribute('max')=='47'
        assert get('Prev').is_disabled()==(tick==0)
        assert get('Next').is_disabled()==(tick==47)
        n,line=self.traces[int(mode=='fault')][tick]
        filename='apbsram.fault.log' if mode=='fault' else 'apbsram.log'
        assert get('Sample').text_content()==f'{filename} · L{n}\n{line}',(mode,tick,n)
        assert get('Time').text_content()==f'第 {tick} 拍 · {(tick+1)*10} ns'
        if tick==2:
            expect(get('Summary')).to_contain_text('STATUS.ERR 1 · APB PSLVERR 0')
        if mode=='fault' and tick in (36,47):
            explain=get('Explain').text_content()
            expected=('370 ns','371 ns') if tick==36 else ('480 ns','1 ns')
            assert all(t in explain for t in expected),explain
        self.layout()

    def exercise(self,path):
        self.load(path)
        get=self.get_node
        self.check_sample(0,'normal')
        for k in ('Summary','Values','Counts','Seed','Mutation','Evidence'):
            expect(get(k)).to_be_visible()
        for name,tick,mode in [('Reject',2,'normal'),('Write',15,'normal'),('Reset',23,'normal'),
                               ('Read1',38,'normal'),('Read2',47,'normal'),
                               ('First',36,'fault'),('Prev',35,'fault'),('Next',36,'fault'),
                               ('Read1',38,'fault'),('Read2',47,'fault'),('Reset',23,'fault'),
                               ('Normal',23,'normal'),('Fault',23,'fault')]:
            self.tap(get(name))
            self.check_sample(tick,mode)
            if name=='First' or name=='Read2' and mode=='fault' or name=='Reject':
                self.shot_by(f'{mode}-{tick}','Values')
        self.tap(get('Sample').locator('..').locator('summary'))
        expect(get('Sample')).to_be_visible()
        self.tap(get('First'))
        self.check_sample(36,'fault')
        self.shot_by('raw-36','Sample')
        for key,t in [('Home',0),('ArrowRight',1),('End',47),('ArrowLeft',46)]:
            get('Range').press(key)
            self.check_sample(t,'fault')
        assert not self.stored()['ran']
        print('PASS',self.w,path,'reset, first deviation, two reads, pointer and keyboard',flush=True)

    def sweep(self):
        get=self.get_node
        for mode,raw in zip(('Normal','Fault'),self.traces):
            self.tap(get(mode))
            get('Range').press('Home')
            records=get('Lab').evaluate("""root=>{
              const out=[]
              const text=k=>root.querySelector('#apbsram'+k).textContent
              for(let i=0;i<50;i++){
                const cells=[...root.querySelectorAll('#apbsramValues [data-match]')]
                    .map(el=>[el.querySelector('b').textContent,el.dataset.match==='true',
                              el.querySelector('small')?.textContent??''])
                out.push([root.dataset.mode,Number(root.dataset.tick),text('Sample'),
                          text('Time'),text('Summary'),cells])
                const button=root.querySelector('#apbsramNext')
                if(button.disabled)break
                button.click()
              }
              return out
            }""")
            assert len(records)==48
            for i,((name,t,sample,time,summary,cells),(n,line)) in enumerate(zip(records,raw)):
                file='apbsram.log' if mode=='Normal' else 'apbsram.fault.log'
                assert name==mode.lower() and t==i and sample==f'{file} · L{n}\n{line}',(name,t,n)
                assert time==f'第 {t} 拍 · {(t+1)*10} ns'
                r=dict(k.split('=',1) for k in line.split()[1:])
                good=dict(k.split('=',1) for k in self.traces[0][i][1].split()[1:])
                assert r['phase'] in summary and f"BUSY {r['busy']}" in summary and f"DONE {r['done']}" in summary
                assert f"STATUS.ERR {r['sticky_err']} · APB PSLVERR {r['err']}" in summary
                if i==36:
                    assert '写STATUS' in summary and '完成读' in summary
                for j,key in enumerate(('cell','rdata','prdata','wdata','held','ready')):
                    same=r[key]==good[key]
                    assert cells[j]==[r[key].upper(),same,'' if same else '原版 '+good[key].upper()],(t,key)
        print('PASS all 96 archived samples with line numbers, times, visible values and matching flags',flush=True)

    def details(self,all_records):
        get=self.get_node
        val=lambda box:box.locator('option').evaluate_all('nodes=>nodes.map(e=>e.value)')
        assert sorted(val(get('Seed')))==sorted(self.counts)
        assert sorted(val(get('Mutation')))==sorted(self.muts)
        tick,mode=(get('Lab').get_attribute('data-'+key) for key in ('tick','mode'))
        for button,x in [('One','1'),('None','76'),('Most',None),('All','all')]:
            self.tap(get(button))
            chosen=get('Seed').input_value()
            if x is not None:
                assert chosen==x
            else:
                assert chosen!='all' and self.counts[chosen]['reset_busy']==max(
                    v['reset_busy'] for k,v in self.counts.items() if k!='all')
        for seed in (list(self.counts) if all_records else ['1','76','200','all']):
            get('Seed').select_option(seed)
            rows=get('Counts').locator('[data-key]').evaluate_all(
                'nodes=>nodes.map(e=>[e.dataset.key,Number(e.dataset.value),Number(e.querySelector("b").textContent)])')
            reference=self.counts[seed]
            assert len(rows)==len(reference)==10
            assert {k:v for k,v,_ in rows}=={k:v for k,_,v in rows}==reference,(seed,rows)
            assert get('Equation').text_content()==f"启动 {reference['start_ok']} = 完成 {reference['ops']} + 复位中断 {reference['reset_busy']}"
            if seed in ('76','all'):
                self.layout()
                self.shot_by('seed-'+seed,'Counts')
        names=list(self.muts) if all_records else [MUTANT,'A_latency_is_4_cycles','S_rdata_not_reset','N_read_returns_wdata']
        for letter in 'DNX':
            self.tap(get('Case'+letter))
            name=get('Mutation').input_value()
            assert name.startswith(letter+'_') and name in get('Evidence').text_content()
        for name in names:
            get('Mutation').select_option(name)
            m=self.muts[name]
            expect(get('Evidence')).to_contain_text(name)
            expect(get('Evidence')).to_contain_text('rtl/'+m['file']+' · L'+'、L'.join(str(x) for x in m['lines']))
            assert get('Evidence').locator('pre').all_text_contents()==[
                m[k]['first']+'\n'+m[k]['result'] for k in ('directed','random')],name
            self.layout()
            if name==MUTANT:
                self.shot_by('mutant-X','Evidence')
        self.check_sample(int(tick),mode)
        print('PASS',self.w,len(self.counts) if all_records else 4,'seed views and',len(names),'paired directed/random errors',flush=True)

    def delayed(self,url):
        # Delay the old document only. Its eventual malformed response must
        # never replace the newly opened lesson or move the selected sample.
        held=[]
        self.p.goto(self.base+'#/home')
        self.ready('home')
        self.p.route(url,lambda route:held.append(route),times=1)
        with self.p.expect_request(url):
            self.p.goto(self.base+'#/'+ROUTES[0])
        self.ready(ROUTES[0])
        assert len(held)==1
        self.load(ROUTES[1])
        self.tap(self.get_node('First'))
        self.check_sample(36,'fault')
        with self.p.expect_request_finished(lambda req:req==held[0].request):
            held[0].fulfill(json={'text':'truncated old response'})
        self.ready(ROUTES[1])
        expect(self.get_node('Lab')).to_have_attribute('data-state','ready')
        self.check_sample(36,'fault')
        self.tap(self.get_node('Read2'))
        self.check_sample(47,'fault')
        print('PASS delayed response from previous route ignored',flush=True)

    def reject(self,paths,files):
        damaged={
            'apbsram.log':files['apbsram.log'].replace('cell=xxxxxxxx','cell=00000000',1),
            'apbsram.fault.log':files['apbsram.fault.log'].replace('cell=deadbeef','cell=12345678',1),
            'trials.json':files['trials.json'].replace('"start_ok": 424','"start_ok": 423',1),
            'mutants.json':files['mutants.json'].replace('got 00000004','got 00000003',1)
        }
        for name,raw in damaged.items():
            url=paths[name]
            assert raw!=files[name]
            self.p.route(url,lambda r:r.fulfill(json={'text':raw}))
            self.load(ROUTES[0],error=True)
            expect(self.q('#apbsramLab [role=alert]')).to_be_visible()
            assert not self.q('#apbsramLab button:enabled,#apbsramLab select:enabled').count()
            self.p.unroute(url)
        self.load(ROUTES[0])
        self.check_sample(0,'normal')
        print('PASS four damaged documents rejected separately and clean evidence reloaded',flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    args.preview=None
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base,sync_playwright() as pw:
        db=json.load(urlopen(base+'api/library',timeout=30))
        paths,files,data=fetch(base,db)
        browser=pw.chromium.launch(channel='chrome')
        for width,path in zip((1440,320,390),ROUTES):
            s=SRAM(browser,base,db,width,args)
            s.traces,s.counts,s.muts=data
            if width==320:
                s.tap('#header [data-action="theme"]')
            s.exercise(path)
            if width==1440:
                s.sweep()
            s.details(width==1440)
            if width==390:
                s.delayed(paths['trials.json'])
                s.reject(paths,files)
            assert not s.errors,s.errors
            s.ctx.close()
        browser.close()


if __name__=='__main__':
    main()
