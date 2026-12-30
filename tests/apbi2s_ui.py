"""APB-to-I²S classroom integration. Independent Chrome profiles on a temporary read-only server."""
import argparse
from contextlib import nullcontext
import csv
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import site

LAB=ROOT/'labs/apbi2s'
ROUTES=['project/apbi2s','lesson/apbi2s-stream','lesson/apbi2s-irq']
NAMES=['logs/apbi2s.log','logs/apbi2s.fault.log','logs/timing.log','probe.sv',
       'vendor/apbi2s/apb_i2s/rtl/verilog/apb_i2s.v']
REG={4:'CTRL',12:'STATUS',16:'THRESH',20:'IRQ_EN',24:'IRQ_PEND',28:'TXDATA',40:'FORMAT'}


def get(url):
    with urlopen(url,timeout=30) as response:
        return json.load(response)


def time_map():
    """Check each APB read against both the original report and the rerun with CLOCK_CHECK."""
    files={x:(LAB/'logs'/x).read_text('utf8').splitlines()
           for x in ('regression.log','sweep-pairs.log','time-replay.log')}
    seen=set()
    with (LAB/'logs/time-map.tsv').open(encoding='utf8') as fh:
        for row in csv.DictReader(fh,delimiter='\t'):
            label,ns=int(row['raw_label']),int(row['real_ns'])
            assert label==10*ns and ns>0
            address,value=row['address'],row['data']
            i,j,k=(int(row[x])-1 for x in ['original_line','replay_line','clock_line'])
            # Both observers fire at the same instant. Either one can print first.
            assert abs(j-k)==1 and j not in seen
            seen.add(j)
            for raw,expected in ((files[row['original_file']][i],label),(files['time-replay.log'][j],ns)):
                assert f'APB read check -- address: 0x{address} -- value: 0x{value} ' in raw,raw
                assert raw.split()[-2:]==[str(expected),'ns'],raw
            check=files['time-replay.log'][k]
            assert check==f'CLOCK_CHECK real_ns={ns}.0 int_ns={ns} fmt_t={ns} addr={address} data={value}',check
    assert len(seen)==2014
    print('PASS 2,014 time labels matched by file/line, address, value, replay and independent time',flush=True)


def observations(raw,fault):
    lines=raw.splitlines()
    def rows(prefix):
        for n,line in enumerate(lines,1):
            if line.startswith(prefix):
                row=dict(x.split('=') for x in line.split()[1:])
                yield {**row,'line':n,'evidence':f'L{n}  {line}'}
    bus=list(rows('APB step='))
    frames=list(rows('FRAME index='))
    errors=list(rows(('IRQ_MISMATCH ','READ_MISMATCH ')))
    assert len(bus)==25 and len(frames)==3
    assert [r['line'] for r in errors]==([160,162,163] if fault else [])
    assert [r['step'] for r in errors]==(['20','21','21'] if fault else [])
    assert f'FINAL start=41 transactions=25 frames=3 samples=193 errors={len(errors)}' in lines
    assert [r['word'] for r in frames]==['a55a8001','7e811234','00000000']
    for n,f in enumerate(frames):
        assert int(f['first'])==45+512*n and int(f['last'])==549+512*n
        assert int(f['index'])==n+1 and f['right']+f['left']==f['word']
    # Follow measured frame boundaries rather than assuming any fixed APB access spacing.
    q=[]
    enable=threshold=sticky=0
    t0=0
    for n,r in enumerate(bus,1):
        t=int(r['tick'])
        assert int(r['step'])==n and t>t0
        addr,data=int(r['addr'],16),int(r['data'],16)
        wr=r['wr']=='1'
        event=0
        for f in frames:
            start=int(f['first'])-4
            if t0<start<=t:
                if q:
                    assert q.pop(0)==f['word']
                else:
                    assert f['word']=='00000000' and t==start==1065
                    event=4
        level=lambda:int(len(q)<=threshold)
        assert int(r['irq_pre'])==int(bool((sticky|level())&enable)),r
        if wr and addr==28 and r['strb']=='f':
            q.append(r['data'])
        if wr and addr==16:
            threshold=data
        if wr and addr==20:
            enable=data
        clear=data&4 if wr and addr==24 and int(r['strb'],16)&1 else 0
        if event and not (fault and clear):
            sticky=4
        elif clear:
            sticky=0
        pend=level()|sticky
        assert int(r['irq_post'])==int(bool(pend&enable))
        if not wr:
            assert ((addr==12 and (data&511)==len(q)) or (addr==24 and data==pend)
                    or (addr==40 and data==2))
        r.update(queue=[x.upper() for x in q] or ['空'],enable=enable,pend=pend)
        t0=t
    assert [bus[i-1]['tick'] for i in (20,21,22)]==['1065','1068','1071']
    if fault:
        assert bus[19]['line']==159 and lines[159]=='IRQ_MISMATCH step=20 tick=1065 expected=1 actual=0'
        assert lines[161]=='READ_MISMATCH step=21 tick=1068 expected=00000005 actual=00000001'
        assert lines[162]=='IRQ_MISMATCH step=21 tick=1068 expected=1 actual=0'
        assert 'SIMULATION FAILED' in raw and '\nEXIT 0\n' in raw.split('SIMULATION FAILED')[1]
        assert raw.rstrip().endswith('IRQ_MISMATCH step=20 tick=1065 expected=1 actual=0')
    return bus,frames,errors


def archives(base):
    project,=[p for p in get(base+'api/library')['projects'] if p['id']=='apbi2s']
    assert project['passed']==2
    keys={f['path']:f['key'] for f in project['files']}
    assert keys[NAMES[0]]==project['logKey']
    urls=[base+'api/text/'+keys[name] for name in NAMES]
    files=[(LAB/name).read_text(encoding='utf-8-sig') for name in NAMES]
    for url,raw in zip(urls,files):
        assert get(url)['text']==raw
    runs=[observations(files[i],bool(i)) for i in range(2)]
    for field,steps in [('irq_post',[20,21]),('irq_pre',[21,22]),('data',[21])]:
        assert [j for j,(a,b) in enumerate(zip(runs[0][0],runs[1][0]),1) if a[field]!=b[field]]==steps
    time_map()
    return urls,files,runs


class View:
    def __init__(self,browser,base,archives,width,shots):
        self.base=base
        self.urls,self.files,self.runs=archives
        self.w,self.shots=width,shots
        self.mobile=width<600
        self.ctx=browser.new_context(viewport={'width':width,'height':{320:640,390:795,1440:800}[width]},
                                     is_mobile=self.mobile,has_touch=self.mobile,locale='zh-CN')
        self.errors=[]
        self.ctx.route('**/*',self.guard)
        self.p=self.ctx.new_page()
        self.p.set_default_timeout(6000)
        self.p.on('pageerror',lambda e:self.errors.append(str(e)))
        self.q=self.p.locator
        self.node=lambda suffix:self.q('#apbi2s'+suffix)
        self.box=self.node('Lab')

    def guard(self,route):
        r=route.request
        if r.method!='GET' or not r.url.startswith(self.base):
            self.errors.append((r.method,r.url))
            return route.abort()
        route.continue_()

    def click(self,selector):
        n=self.q(selector) if isinstance(selector,str) else selector
        (n.tap if self.mobile else n.click)()

    def visit(self,path,bad=False):
        url=self.base+'#/'+path
        self.p.reload() if url==self.p.url else self.p.goto(url)
        name='/'.join(path.split('/')[:2])
        state='error' if bad else 'ready'
        self.q(f'#main[data-route="{name}"] #apbi2sLab[data-state="{state}"]').wait_for(timeout=12000)
        assert self.box.count()==1
        assert not self.errors,self.errors

    def fit(self):
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        clipped=self.box.evaluate("""b=>[...b.querySelectorAll('*')].filter(e=>e.clientWidth>1 &&
          e.scrollWidth>e.clientWidth+2 && !['auto','scroll'].includes(getComputedStyle(e).overflowX))
          .map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
        assert not clipped,(self.w,clipped)
        assert not self.errors,self.errors

    def shot(self,name,selector):
        if not self.shots:
            return
        self.q(selector).first.evaluate("e=>e.scrollIntoView({block:'center'})")
        self.p.screenshot(path=self.shots/f'{self.w}-{name}.png',animations='disabled')

    def check(self,step,bug):
        rows,frames,_=self.runs[bug]
        r=rows[step-1]
        expect(self.box).to_have_attribute('data-step',str(step))
        expect(self.box).to_have_attribute('data-mode','fault' if bug else 'normal')
        # A single DOM snapshot per visit avoids reading parts of different UI updates.
        v=self.box.evaluate("""b=>{
          const get=k=>b.querySelector('#apbi2s'+k), rail=get('Range');
          const texts=(el,s)=>[...el.querySelectorAll(s)].map(x=>x.textContent);
          return {tick:b.dataset.tick,clock:b.dataset.clock,counter:get('Counter').textContent,
              pclk:get('Clock').textContent,range:[rail.value,rail.max,rail.getAttribute('aria-valuetext')],
              disabled:[get('Prev').disabled,get('Next').disabled],reg:get('Reg').textContent,
              data:get('Data').textContent,queue:texts(get('Fifo'),'code'),note:get('Note').textContent,
              cards:[...get('Compare').querySelectorAll(':scope>div')].map(e=>[
                  e.classList.contains('aiChosen'),texts(e,'span'),texts(e,'code')]),
              raw:get('Raw').textContent,
              frames:[...get('Frames').querySelectorAll('button')].map(e=>[
                  e.dataset.aiFrame,texts(e,'span'),texts(e,'small')])};
        }""")
        assert (v['tick'],v['clock'])==(str(step-1),r['tick'])
        assert v['counter']==f'第 {step} / 25 笔' and v['pclk']=='PCLK 计数 '+r['tick']
        assert v['range']==[str(step-1),'24',f"第 {step} 笔，PCLK 计数 {r['tick']}"]
        assert v['disabled']==[step==1,step==25]
        wr=r['wr']=='1'
        addr=int(r['addr'],16)
        assert v['reg']==('写入 ' if wr else '读回 ')+REG[addr]+f' · 0x{addr:02X}'
        assert v['data']=='0x'+r['data'].upper()+(f"　PSTRB={int(r['strb'],16):04b}" if wr else '')
        assert v['queue']==r['queue'] and v['note'].strip()
        assert len(v['cards'])==2 and len(v['frames'])==3
        raw=[]
        for i,(bus,_,_) in enumerate(self.runs):
            entry=bus[step-1]
            raw.append(('注错' if i else '正常')+'  '+entry['evidence'])
            assert v['cards'][i]==[i==bug,
                [f"IRQ {entry['irq_pre']} → {entry['irq_post']}",
                 f"PEND 0x{entry['pend']:02X}",f"EN 0x{entry['enable']:02X}"],
                [] if wr else ['读回 '+entry['data'].upper()]],v['cards'][i]
        raw.extend('注错  '+e['evidence'] for e in self.runs[1][2] if int(e['step'])==step)
        raw.extend(f['evidence'] for f in frames)
        assert v['raw'].splitlines()==raw
        for n,f in enumerate(frames):
            idx,sides,small=v['frames'][n]
            assert idx==str(n) and sides==['左 '+f['left'].upper(),'右 '+f['right'].upper()]
            assert small[0]==f"PCLK {f['first']}–{f['last']}"
            assert small[1].endswith('L'+str(f['line']))

    def sweep(self):
        self.visit(ROUTES[0])
        for bug in (0,1):
            self.click(self.node('Fault' if bug else 'Normal'))
            self.node('Range').focus()
            self.p.keyboard.press('Home')
            for n in range(1,26):
                if n!=1:
                    self.p.keyboard.press('ArrowRight')
                self.check(n,bug)
        print('PASS 25 × 2 APB visits, queue at 3 boundaries, both IRQ samples, errors and raw line numbers',flush=True)

    def open(self,suffix):
        details=self.node(suffix).locator('xpath=ancestor::details[1]')
        if details.get_attribute('open') is None:
            self.click(details.locator('summary'))
        expect(self.node(suffix)).to_be_visible()

    def timing(self):
        self.open('Times')
        lines=self.files[2].splitlines()
        for suffix,positions,ns in [('ReadTime',[86,157],1000),('FaultTime',[340,367],78376)]:
            self.click(self.node(suffix))
            expect(self.node(suffix)).to_have_attribute('aria-pressed','true')
            t=self.node('Times')
            assert t.locator('b').all_text_contents()==[f'{k} · 实测 {ns}.0 ns' for k in ('上游默认','设为 ns 后')]
            for i,n in enumerate(positions):
                stamp=ns if i else ns*10
                assert lines[n-2].endswith(f'{stamp} ns')
                assert lines[n-1].endswith(f'real_ns={ns}.0 fmt_t={stamp}')
                assert t.locator('pre').nth(i).text_content()==f'L{n-1}  {lines[n-2]}\nL{n}  {lines[n-1]}'
            self.fit()
        self.shot('time','#apbi2sTimes')

    def source(self):
        self.open('Raw')
        for button,idx,lo,hi in [('Probe',3,27,129),('Rtl',4,576,592)]:
            self.click(self.node(button))
            pre=self.q('dialog[open] pre.aiSource')
            rows=self.files[idx].splitlines()
            expect(pre).to_be_visible()
            assert pre.text_content().splitlines()==[f'{i:3}  {rows[i-1]}' for i in range(lo,hi+1)]
            assert pre.evaluate('e=>e.scrollWidth<=e.clientWidth+2')
            self.click('dialog[open] [data-action=close]')

    def exercise(self):
        for i,route in enumerate(ROUTES):
            self.visit(route)
            if self.w==390 and i==0:
                self.click('#header [data-action=theme]')
            self.check(19 if i==2 else 4,0)
            self.fit()
            self.click(self.node('Diff'))
            self.check(20,1)
            self.click(self.node('Next'))
            self.check(21,1)
            self.fit()
            self.click(self.node('Prev'))
            self.check(20,1)
            self.click(self.node('Normal'))
            self.check(20,0)
        for step in [4,10,15,19,20,21,22]:
            self.click(f'[data-ai-step="{step-1}"]')
            self.check(step,0)
            self.fit()
        for i,step in enumerate((7,9,20)):
            self.click(f'[data-ai-frame="{i}"]')
            self.check(step,0)
            expect(self.node('Counter')).to_be_in_viewport()
        self.click(self.node('Diff'))
        self.shot('compare','#apbi2sCompare')
        self.shot('frames','#apbi2sFrames')
        self.open('Raw')
        self.shot('raw','#apbi2sRaw')
        self.fit()
        self.source()
        self.timing()
        self.check(20,1)
        print('PASS',self.w,'all routes, shortcuts, frame links, raw lines, two source excerpts, upstream ×10 time scale',flush=True)

    def bookmark(self):
        for path,step,bug in [(ROUTES[1],20,0),(ROUTES[2],20,1),(ROUTES[2],25,1)]:
            self.visit(path)
            self.click(self.node('Diff'))
            if not bug:
                self.click(self.node('Normal'))
            if step==25:
                self.node('Range').focus()
                self.p.keyboard.press('End')
            self.check(step,bug)
            self.node('Note').evaluate("e=>e.scrollIntoView({block:'center'})")
            self.click(self.node('NoteHere'))
            expect(self.q('#note')).to_be_focused()
            draft=f'对照第 {step} 笔 · {path}'
            self.q('#note').fill(draft)
            expect(self.q('#rdNoteMark')).to_contain_text(f'第 {step} 笔')
            self.p.goto(self.base+'#/home')
            link=self.q('.rdResume')
            expect(link).to_have_attribute('href',f'#/{path}/at/work')
            label=('注错' if bug else '原版')+f'第 {step} 笔'
            expect(link).to_contain_text(label)
            self.click(link)
            self.check(step,bug)
            expect(self.box).to_be_in_viewport()
            self.visit(path+'/note')
            expect(self.q('#note')).to_have_value(draft)
            expect(self.q('#rdNoteMark')).to_contain_text(label)
            self.click('#rdNoteMark')
            self.check(step,bug)
            expect(self.box).to_be_in_viewport()
        print('PASS',self.w,'bookmark + note at access 20 in both modes and fault access 25',flush=True)

    def corrupt(self):
        cases=[(i,'') for i in range(5)]+[(0,self.files[1]),(1,self.files[0])]
        for i,old,new in [(0,'irq_post=1','irq_post=0'),(1,'IRQ_MISMATCH step=20','IRQ_MISMATCH step=21'),
                          (1,'expected=00000005','expected=00000001'),(0,'word=a55a8001','word=a55a8000'),
                          (2,'real_ns=1000.0','real_ns=10000.0'),(2,'fmt_t=783760','fmt_t=78376'),
                          (3,'before_irq=irq','before_irq=1'),(4,'module ','module broken_')]:
            cases.append((i,self.files[i].replace(old,new,1)))
        cases.append((1,self.files[1][:-80]))
        for pos,(i,data) in enumerate(cases):
            assert data!=self.files[i],i
            hits=[]
            def intercept(route):
                hits.append(route.request.url)
                route.fulfill(json={'text':data})
            self.p.route(self.urls[i],intercept)
            try:
                self.visit(ROUTES[1+pos%2],True)
                assert hits and not self.box.locator('button,input,a').count()
                expect(self.box.locator('[role=alert]')).to_be_visible()
            finally:
                self.p.unroute(self.urls[i],intercept)
        self.visit(ROUTES[0])
        self.p.reload()
        self.q('#apbi2sLab[data-state=ready]').wait_for()
        self.check(4,0)
        print('PASS',len(cases),'missing, swapped, changed and truncated inputs fail closed, healthy reload restores',flush=True)

    def close(self):
        self.ctx.close()
        assert not self.errors,self.errors


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base,sync_playwright() as pw:
        data=archives(base)
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            v=View(browser,base,data,width,args.shots)
            if width==1440:
                v.sweep()
            v.exercise()
            v.bookmark()
            if width==1440:
                v.corrupt()
            v.close()
        browser.close()


if __name__=='__main__':
    main()
