"""Check the line 314 drill against archived Verilator databases. No jobs, no file extraction."""
import argparse
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
import tarfile
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import site

ROUTE='lesson/job-apbi2s-coverage'
FOLDER=ROOT/'research/round26/branch'
LAB=ROOT/'labs/apbi2s'
RTL='vendor/apbi2s/apb_i2s/rtl/verilog/'
PATHS=['logs/coverage.log',RTL+'apb_i2s.v',RTL+'apb_i2s_core.v','logs/sweep.log']
PIN='cc774b3a150b8aa279fc81fbc01f5585b1834c7e3272949bb322162a03c69cee'
SOURCE='assign rx_in = loopback_i ? sd_q : i2s_sd_i;'


def get(url):
    with urlopen(url,timeout=30) as f:
        return json.load(f)


def database():
    """Recover page, direction, count and original one-based line number independently of the UI."""
    source=FOLDER/'full-cov.tar.gz'
    assert sha256(source.read_bytes()).hexdigest()==PIN
    status={}
    points={}
    report=None
    with tarfile.open(source,'r|gz') as archive:
        for member in archive:
            if not member.isfile():
                continue
            data=archive.extractfile(member).read()
            if member.name=='results.txt':
                for line in data.decode().splitlines():
                    if not line.strip():
                        continue
                    test,state=line.split()
                    key=tuple(test.split('__'))
                    assert key not in status
                    status[key]=state
            elif member.name=='coverage.html':
                obj,_=json.JSONDecoder().raw_decode(data.decode().split('const DATA = ',1)[1])
                report=obj['apb_i2s_core.v']
            elif member.name.endswith('.dat'):
                key=re.fullmatch(r'dats/cov_([a-z0-9_]+)__([a-z0-9_]+)\.dat',member.name).groups()
                assert key not in points and data.startswith(b'# SystemC::Coverage-3\n')
                arms={}
                for match in re.finditer(rb'/apb_i2s_core\.v\x01l\x02314\x01[^\n]+',data):
                    line=match[0].split(b"'",1)[0]
                    fields=dict(k.split(b'\x02',1) for k in line.split(b'\x01')[1:])
                    if fields[b't']!=b'branch':
                        continue
                    arm=fields[b'o']
                    assert fields[b'n']=={b'cond_then':b'37',b'cond_else':b'38'}[arm]
                    assert fields[b'h']==b'tb_apb_i2s.apb_i2s_inst0.u_core'
                    assert fields[b'page'].startswith(b'v_branch/') and arm not in arms
                    arms[arm]=(fields[b'page'].decode().split('/')[1],
                               int(match[0].rsplit(b' ',1)[-1]),1+data.count(b'\n',0,match.start()))
                if arms:
                    left,right=arms[b'cond_then'],arms[b'cond_else']
                    assert left[0]==right[0]
                    points[key]=[left[0],left[1],right[1],left[2],right[2]]
                else:
                    points[key]=[]
    configs=sorted({c for c,_ in status})
    names=sorted({n for _,n in status})
    assert len(configs)==13 and len(names)==25
    assert set(product(configs,names))==set(status)==set(points)
    assert Counter(status.values())=={'PASS':301,'SKIP':24}
    with_point=[[*key,status[key],*v] for key,v in points.items() if v]
    missing=[[*key,status[key]] for key,v in points.items() if not v]
    assert len(with_point)==275 and len(missing)==50
    assert {r[0] for r in missing}=={'tx_only','tx_only_sync'}
    assert Counter(r[2] for r in missing)=={'PASS':36,'SKIP':14}
    assert sum(r[2]=='SKIP' and r[5]>0 for r in with_point)==10
    assert report['src'][313].strip()==SOURCE
    def stats(rows):
        return [[max(r[i] for r in rows),sum(r[i]>0 for r in rows)] for i in (4,5)]
    groups=sorted(set(r[3] for r in with_point))
    inst={g:stats([r for r in with_point if r[3]==g]) for g in groups}
    acc=stats(with_point)
    for kind,cells,hit,total in [('acc',[acc],2,2),('inst',list(inst.values()),6,8)]:
        orig=report['v'][kind]['v_branch']['lines']['314']
        assert (orig['hit'],orig['tot'],orig['w'])==(hit,total,[])
        expected=sorted((k,v,n) for pair in cells for k,(v,n) in zip(['cond_then','cond_else'],pair))
        assert sorted((p['k'],p['c'],p['n']) for p in orig['d'])==expected
    return configs,names,with_point,missing,inst,acc


def evidence(base):
    db=get(base+'api/library')
    project,=[p for p in db['projects'] if p['id']=='apbi2s']
    files={f['path']:f['key'] for f in project['files']}
    urls=[base+'api/text/'+k for k in [db['branchKey']]+[files[path] for path in PATHS]]
    bodies=[get(url)['text'] for url in urls]
    assert bodies==[path.read_text('utf-8-sig') for path in [FOLDER/'branch.json']+[LAB/p for p in PATHS]]
    configs,names,rows,missing,inst,acc=database()
    exp=json.loads(bodies[0])
    assert sorted(exp['rows'])==sorted(rows) and sorted(exp['missing'])==sorted(missing)
    assert exp['inst']==inst and exp['acc']==acc and exp['files']==325 and exp['source']==SOURCE
    summary,top,core,sweep=[raw.splitlines() for raw in bodies[1:]]
    assert 'TX_EN != 0' in top[110] and 'RX_EN != 0' in top[111]
    assert 'pwdata_i[12] & TX_USE & RX_USE' in top[342]
    assert 'loopback_i' in top[397] and 'ctrl_loop' in top[397] and core[313].strip()==SOURCE
    by_key={}
    for i,text in enumerate(sweep,1):
        q=text.split()
        if len(q)>2 and q[0] in configs and q[1] in names:
            assert (q[0],q[1]) not in by_key
            by_key[(q[0],q[1])]=(i,text)
    assert len(by_key)==325
    for cfg,name,state,*rest in rows+missing:
        assert by_key[cfg,name][1].split()[-1]==state
    totals={i:s.strip() for i,s in enumerate(summary,1)
            if re.match(r'^\s*(waived|accumulated|per-instance)\s+',s)}
    assert len(totals)==3 and any('branch 92/92' in s for s in totals.values())
    assert any('branch 794/800' in s for s in totals.values())
    print('PASS 325 Verilator .dat + results + HTML, 275 branch pairs, 50 absent, 24 SKIP, Icarus rows',flush=True)
    return urls,bodies,configs,names,{(r[0],r[1]):r for r in rows+missing},inst,acc,by_key,totals


# Use the real select change events and capture every displayed database rather than reading internal state.
VISIT="""box=>{
    const cfg=box.querySelector('#bcConfig'),name=box.querySelector('#bcCase');
    const change=(el,value)=>{el.value=value; el.dispatchEvent(new Event('change',{bubbles:true}))};
    const rows=[];
    for(const c of cfg.options){
        change(cfg,c.value);
        for(const t of name.options){
            change(name,t.value);
            const test=box.querySelector('#bcTest');
            rows.push([box.dataset.config,box.dataset.case,test.querySelector('strong').textContent,
                [...test.querySelectorAll('.bcPair span')].map(x=>x.textContent),
                [...test.querySelectorAll('p')].map(x=>x.textContent),
                box.querySelector('#bcLines').textContent]);
        }
    }
    return rows
}"""


class Visit:
    def __init__(self,browser,base,files,w,shots):
        self.base,self.w,self.shots=base,w,shots
        (self.urls,self.bodies,self.configs,self.names,self.cases,self.inst,
         self.acc,self.sweep,self.totals)=files
        self.mobile=w<500
        self.errors=[]
        self.ctx=browser.new_context(viewport={'width':w,'height':{320:640,390:790,1440:800}[w]},
                                     is_mobile=self.mobile,has_touch=self.mobile,locale='zh-CN')
        self.ctx.route('**/*',self.guard)
        self.p=self.ctx.new_page()
        self.p.on('pageerror',lambda e:self.errors.append(str(e)))
        self.p.set_default_timeout(8000)
        self.q=self.p.locator
        self.lab=self.q('#branchCase')

    def guard(self,r):
        if r.request.method!='GET' or not r.request.url.startswith(self.base):
            self.errors.append(r.request.url)
            return r.abort()
        return r.continue_()

    def click(self,selector):
        loc=self.q(selector)
        (loc.tap if self.mobile else loc.click)()

    def load(self,bad=False):
        self.p.goto(self.base+'#/'+ROUTE)
        self.q('#branchCase[data-state='+('error' if bad else 'ready')+']').wait_for()
        assert self.lab.count()==1 and not self.errors,self.errors

    def fit(self,shot=None,target='#bcTest'):
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        clipped=self.lab.evaluate("""b=>[...b.querySelectorAll('*')].filter(e=>e.clientWidth&&
            e.scrollWidth>e.clientWidth+2&&!['scroll','auto'].includes(getComputedStyle(e).overflowX))
            .map(e=>[e.id,e.tagName,e.scrollWidth,e.clientWidth])""")
        assert not clipped,(self.w,clipped)
        if shot and self.shots:
            self.q(target).evaluate("e=>e.scrollIntoView({block:'center'})")
            self.p.screenshot(path=self.shots/f'branch-{self.w}-{shot}.png',animations='disabled')

    def check_mode(self,inst):
        expect(self.lab).to_have_attribute('data-view','instance' if inst else 'source')
        for button,pressed in [('Inst',inst),('Acc',not inst)]:
            expect(self.q('#bc'+button)).to_have_attribute('aria-pressed',str(pressed).lower())
        meter=self.q('#bcMeter').inner_text()
        assert ('6 / 8' if inst else '2 / 2') in meter and '未豁免' in meter
        cells=self.q('#bcGrid .bcGroup')
        view=self.inst if inst else {'source':self.acc}
        assert cells.count()==len(view)
        for i,(group,counts) in enumerate(view.items()):
            el=cells.nth(i)
            if inst:
                assert el.locator('button').inner_text()==group
                configs=sorted({r[0] for r in self.cases.values() if len(r)>3 and r[3]==group})
                assert sorted(el.locator('small').inner_text().split(' · '))==configs
            for j,(val,hits) in enumerate(counts):
                cell=el.locator('.bcPair span').nth(j)
                assert cell.locator('b').text_content()==f'{val:,}'
                assert ('bcHit' if val else 'bcMiss') in cell.get_attribute('class')
                assert (f'有计数的库 {hits}' if hits else '未命中') in cell.text_content()
        assert self.q('#bcGrid .bcMiss').count()==(2 if inst else 0)

    def one(self,cfg,name):
        assert self.q('#bcConfig').input_value()==self.lab.get_attribute('data-config')==cfg
        assert self.q('#bcCase').input_value()==self.lab.get_attribute('data-case')==name
        row=self.cases[cfg,name]
        assert self.q('#bcTest strong').text_content()==f'{row[2]} · cov_{cfg}__{name}.dat'
        test=self.q('#bcTest').inner_text()
        assert ('不适用' in test)==(row[2]=='SKIP')
        if len(row)==3:
            assert '没有' in test and not self.q('#bcTest .bcPair').count()
        else:
            assert row[3] in test
            assert self.q('#bcTest b').all_text_contents()==[f'{n:,}' for n in row[4:6]]
        self.fit()

    def matrix(self):
        assert self.q('#bcConfig option').all_text_contents()==self.configs
        assert self.q('#bcCase option').all_text_contents()==self.names
        rows=self.lab.evaluate(VISIT)
        assert len(rows)==325
        assert {(r[0],r[1]) for r in rows}==set(self.cases)
        top,core=(self.bodies[i].splitlines() for i in (2,3))
        for cfg,name,head,cells,info,lines in rows:
            row=self.cases[cfg,name]
            assert head==f'{row[2]} · cov_{cfg}__{name}.dat'
            assert ('不适用' in info[-1])==(row[2]=='SKIP')
            if len(row)==3:
                assert not cells and '没有' in info[0]
            else:
                assert info[0]==row[3]
                assert cells==[f'{k}{row[4+i]:,}dat 第 {row[6+i]} 行'
                    for i,k in enumerate(('内部环回','外部输入'))],(cfg,name,cells)
            line,raw=self.sweep[cfg,name]
            shown=lines.splitlines()
            assert shown[0]==f'sweep.log L{line}  {raw}'
            for i in (111,112,343,398):
                assert f'apb_i2s.v L{i}  {top[i-1].strip()}' in shown
            assert f'apb_i2s_core.v L314  {core[313].strip()}' in shown
            for n,text in self.totals.items():
                assert f'coverage.log L{n}  {text}' in shown
        print('PASS 13 × 25 selections, names, PASS/SKIP, page IDs, arm counts and all displayed evidence lines',flush=True)

    def learn(self):
        self.load()
        if self.w==390:
            self.click('#header [data-action=theme]')
        expect(self.lab).to_contain_text('10 个 SKIP')
        self.check_mode(False)
        self.one('default','loopback')
        self.fit('source','#bcMeter')
        self.click('#bcInst')
        self.check_mode(True)
        self.fit('instance','#bcGrid')
        for i,group in enumerate(self.inst):
            self.click(f'[data-bc-group="{i}"]')
            cfg,name=(self.lab.get_attribute('data-'+k) for k in ('config','case'))
            self.one(cfg,name)
            row=self.cases[cfg,name]
            assert row[2]=='PASS' and row[3]==group
            expect(self.q('#bcConfig')).to_be_in_viewport()
        for cfg,name in [('default','loopback'),('rx_only','rx_formats'),('rx_only','loopback'),
                         ('tx_only','tx_formats')]:
            self.click(f'[data-bc="{cfg}/{name}"]')
            self.one(cfg,name)
            if cfg=='rx_only' and name=='loopback':
                self.fit('skip')
        self.q('#bcCase').select_option('loopback')
        self.one('tx_only','loopback') # skipped AND no point
        self.q('#bcConfig').select_option('rx_only_open')
        self.one('rx_only_open','loopback')
        self.click('#branchCase summary')
        expect(self.q('#bcLines')).to_be_visible()
        self.fit('evidence','#bcLines')
        self.click('#bcAcc')
        self.check_mode(False)
        self.one('rx_only_open','loopback')
        self.click('#bcInst')
        self.one('rx_only_open','loopback')
        for key,answer,term in [('all',False,'保留实例'),('seed',False,'发送'),('scope',True,'6/8')]:
            self.click(f'[data-bc-judge="{key}"]')
            expect(self.q('#bcAnswer')).to_have_attribute('data-correct',str(answer).lower())
            expect(self.q('#bcAnswer')).to_contain_text(term)
        self.fit('decision','#bcAnswer')
        if self.w==1440:
            self.matrix()
        self.click('#quiz [data-action="answer:0"]')
        expect(self.q('#quiz .feedback.bad')).to_be_visible()
        self.click('#quiz [data-action="answer:1"]')
        expect(self.q('#quiz .feedback.right')).to_be_visible()
        self.click('#branchCase a[href="#/lesson/apbi2s-irq"]')
        self.q('#apbi2sLab[data-state=ready]').wait_for()
        assert not self.errors,self.errors
        print('PASS',self.w,'source/instance, four pages, shortcuts, SKIP, absent, both, judgments, quiz and IRQ link',flush=True)

    def corrupt(self):
        variants=[(i,'') for i in range(5)]
        for i,old,new in [(0,'"files":325','"files":324'),
                          (1,'branch 794/800','branch 800/800'),
                          (2,'pwdata_i[12] & TX_USE','pwdata_i[12] | TX_USE'),
                          (3,'sd_q : i2s_sd_i','i2s_sd_i : sd_q'),
                          (4,self.sweep['rx_only','loopback'][1],self.sweep['rx_only','loopback'][1].replace('SKIP','PASS'))]:
            assert old in self.bodies[i]
            variants.append((i,self.bodies[i].replace(old,new,1)))
        variants.extend([(0,self.bodies[0][:-8]),(2,self.bodies[3])])
        for idx,bad in variants:
            assert self.bodies[idx]!=bad
            self.p.goto(self.base+'#/home')
            self.q('#main[data-route=home]').wait_for()
            hits=[]
            def replace(r):
                hits.append(r.request.url)
                r.fulfill(json={'text':bad})
            self.p.route(self.urls[idx],replace)
            try:
                self.load(True)
                assert hits
                expect(self.lab.locator('[role=alert]')).to_be_visible()
                assert not self.lab.locator('button,select,input').count()
            finally:
                self.p.unroute(self.urls[idx],replace)
        self.p.reload()
        self.q('#branchCase[data-state=ready]').wait_for()
        self.one('default','loopback')
        self.check_mode(False)
        print('PASS',len(variants),'corruptions covering all 5 inputs, quarantine and restore',flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base,sync_playwright() as pw:
        files=evidence(base)
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            v=Visit(browser,base,files,width,args.shots)
            v.learn()
            if width==1440:
                v.corrupt()
            v.ctx.close()
            assert not v.errors,v.errors
        browser.close()


if __name__=='__main__':
    main()
