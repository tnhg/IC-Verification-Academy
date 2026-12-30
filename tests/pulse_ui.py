"""VGA teaching instruments. Fresh Chrome contexts, temporary GET-only service, no simulators."""
import argparse
import hashlib
import json
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
import server

WIN = 'lesson/sv-pulse-window'
BOOT = 'lesson/job-first-pixel'
VGA = 'project/vga'
FILES = {
    'window.log': 'labs/pulsewin/logs/window.log',
    'window.sv': 'labs/pulsewin/window.sv',
    'vga_timing.v': 'labs/vga/vendor/vga/rtl/vga_timing.v',
    'startup.v': 'labs/vga/startup.v',
    'language.log': 'labs/vga/logs/language.log',
    'xsim-v.log': 'research/round23/startup/xsim-v.log',
    'xsim-sv.log': 'research/round23/startup/xsim-sv.log',
}
TIMES = (10,40,80,120)
RUNS = ('language.log','language.log','xsim-v.log','xsim-sv.log')


@contextmanager
def site():
    class ReadOnly(server.App):
        def do_POST(self):
            self.reject_post(405)
        def log_message(self, *args):
            pass
    with tempfile.TemporaryDirectory(prefix='pulse-ui-') as tmp, server.make_server(0, Path(tmp)) as srv:
        srv.RequestHandlerClass = ReadOnly
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{srv.server_port}/'
            assert not srv.batches.history()
        finally:
            srv.shutdown()
            thread.join(5)


class Evidence:
    def __init__(self, base):
        self.meta = json.load(urlopen(base+'api/library'))['pulseWin']
        self.files = {}
        for name, path in FILES.items():
            raw = (ROOT/path).read_text(encoding='utf-8')
            meta = self.meta[name]
            assert hashlib.sha256(raw.encode()).hexdigest()==meta['sha'], name
            assert json.load(urlopen(base+'api/text/'+meta['key']))['text'].replace('\r','')==raw
            self.files[name] = raw
        self.points = {}
        for prefix, key, ids in [('COL','x',range(800)),('EDGE','tick',range(2619,2636)),('LINE','y',range(525))]:
            rows = [(n,line) for n,line in enumerate(self.files['window.log'].splitlines(),1)
                    if line.startswith(prefix+' ')]
            assert len(rows)==len(ids)
            for value,(n,line) in zip(ids,rows):
                assert line.startswith(f'{prefix} {key}={value} ')
                self.points[prefix,value] = f'{n}   {line}'
        for x in range(800):
            bits = self.bits(x)
            assert self.points['COL',x].endswith(' de='+bits[0]+' h='+bits[1:])
        for y in range(525):
            assert self.points['LINE',y].endswith(
                f' vs={int(y not in (490,491))} base=96 later=96 diffs={2*(y+1)}')
        for n in range(2619,2636):
            x = (n-3)//4
            before,after = self.bits((n-4)//4)[1:],self.bits(x)[1:]
            assert self.points['EDGE',n].endswith(f' en={int(n%4==3)} before={before} after={after} x={x}')
        assert 'WRAP x=0 y=0 de=1 h=11 v=1\nRESULT accepted=420001 held=1260003 visible=307200 vs_low=1600 first=656 differences=1050' in self.files['window.log']
        self.samples = {}
        for i,name in enumerate(RUNS):
            cmd, count = '', 0
            for number,line in enumerate(self.files[name].splitlines(),1):
                if line.startswith(('$ iverilog ','$ xvlog ')):
                    cmd=line
                if not line.startswith('BOOT ns='):
                    continue
                if name=='language.log' and ('-g2005' if i==0 else '-g2012') not in cmd:
                    continue
                data = dict(part.split('=',1) for part in line.split()[1:])
                t = int(data['ns'])
                assert t==TIMES[count] and int(data['x'])==max(0,count-1)
                assert data['active']==str(int(t>=40))
                assert data['colour']==('xx' if i==1 and t<80 else 'ff')
                assert data['rgb']==('00' if t<80 else 'xx' if i==1 and t==80 else 'ff')
                self.samples[i,t] = cmd,number,line,data
                count+=1
            assert count==4 and cmd
            if i>=2:
                assert (' -sv ' in cmd)==(i==3)
        assert 'FATAL: startup.v:23: FIRST_PIXEL actual=xx expected=ff' in self.files['language.log']
        print('PASS archives | 7 hashes | 800 columns | 525 lines | 17 edges | 4 builds x 4 pin samples')

    @staticmethod
    def bits(x):
        return ''.join(str(int(v)) for v in (x<640, not 656<=x<752, not 657<=x<753))


# Sample the actual SVG at button centres, not only the textual readout.
GEOMETRY = r"""graph=>{
 const trace=graph.querySelector('.pwTrace'), read=sel=>[...trace.querySelectorAll(sel)]
 const rect=e=>e.getBoundingClientRect(),mid=r=>r.top+r.height/2
 const buttons=read('button[data-pos]'),labels=read('b').slice(1),cursor=rect(trace.querySelector('i.pwSelected'))
 const waves=read('svg').map((e,k)=>{
   const path=e.querySelector('path'),s=rect(e),label=rect(labels[k])
   const values=buttons.map(b=>{
     const r=rect(b),x=r.x+r.width/2
     if(!path)return '?'
     let l=0,h=path.getTotalLength()
     const pt=u=>path.getPointAtLength(u).matrixTransform(e.getScreenCTM())
     for(let n=0;n<18;n++){const m=(l+h)/2;if(pt(m).x<x)l=m;else h=m}
     const y=pt(h).y
     return y<s.top+s.height*.35?'1':y>s.top+s.height*.65?'0':'?'
   })
   return {dy:Math.abs(mid(label)-mid(s)),inside:s.top>=cursor.top-1&&s.bottom<=cursor.bottom+1,values}
 })
 return {waves,ids:buttons.map(b=>+b.dataset.pos),fit:buttons.every(b=>{
   const range=document.createRange();range.selectNodeContents(b)
   return range.getClientRects().length===1&&b.scrollWidth<=b.clientWidth+1
 }),selected:buttons.filter(b=>b.getAttribute('aria-pressed')==='true'&&Math.abs(rect(b).x-cursor.x)<1).map(b=>+b.dataset.pos)}
}"""


class Trial:
    def __init__(self, browser, base, evidence, shots, width):
        self.w, self.base, self.ev, self.shots = width, base, evidence, shots
        self.mobile = width<600
        self.errors=[]
        self.ctx=browser.new_context(viewport={'width':width,'height':{320:640,390:790,1440:710}[width]},
                                     is_mobile=self.mobile,has_touch=self.mobile,locale='zh-CN')
        self.p=self.ctx.new_page()
        self.p.set_default_timeout(6500)
        self.p.on('pageerror',lambda e:self.errors.append(str(e)))
        self.p.on('request',lambda r:self.errors.append(r.url) if r.method!='GET' else None)
        self.q=self.p.locator

    def tap(self, selector):
        el=self.q(selector).first
        (el.tap if self.mobile else el.click)()

    def bounds(self):
        self.p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), self.p.url
        assert not self.errors,self.errors

    def shot(self, name, sel):
        self.q(sel).first.evaluate("e=>e.scrollIntoView({block:'center'})")
        if self.shots:
            self.p.screenshot(path=self.shots/f'{self.w}-{name}.png',animations='disabled')

    def ready(self, path, status='ready'):
        self.q(f'#main[data-route="{path}"]').wait_for()
        if path!=VGA:
            root='#pulseWin' if path==WIN else '#bootStudy'
            self.q(f'{root}[data-state={status}]').wait_for()
        self.bounds()

    def follow(self, source, path):
        self.tap(f'{source} a[href="#/{path}"]:visible')
        self.ready(path)

    def popup(self, button, name):
        self.tap('#'+button)
        code=self.q('dialog[open] .pwCode')
        code.wait_for()
        assert code.text_content().strip()==self.ev.files[name].strip(),name
        assert self.q('dialog[open]').evaluate('d=>d.scrollWidth<=d.clientWidth+1')
        self.tap('dialog[open] [data-action=close]')
        self.q('dialog[open]').wait_for(state='hidden')

    def graph(self, x, shown=True):
        root=self.q('#pulseWin')
        assert root.get_attribute('data-x')==str(x)
        assert root.get_attribute('data-shown')==('yes' if shown else 'no')
        g=self.q('#pwGraph').evaluate(GEOMETRY)
        assert len(g['waves'])==3 and g['fit'] and g['selected']==[x],g
        for k,w in enumerate(g['waves']):
            assert w['dy']<=1 and w['inside'],(self.w,x,k,w)
            for j,xx in enumerate(g['ids']):
                assert w['values'][j]==('?' if not shown and k==2 else self.ev.bits(xx)[k]),(k,xx,w)
        if shown:
            assert self.q('#pwCol').text_content()==self.ev.points['COL',x]
            values=self.ev.bits(x)
            for k,bit in zip(('de','A','B'),values):
                assert k+' = '+bit in self.q('#pwCompare').text_content()
        self.bounds()

    def guess(self, a,b,verdict):
        self.q('#pwG1').fill(str(a))
        self.q('#pwG2').fill(str(b))
        self.tap('#pwGuess [type=submit]')
        expect(self.q('#pwVerdict')).to_contain_text(verdict)

    def resize(self):
        for w,cols in [(320,7),(1440,11)]:
            self.p.set_viewport_size({'width':w,'height':700})
            expect(self.q('#pwGraph button')).to_have_count(cols)
            self.graph(656,False)
            expect(self.q('#pwG1')).to_have_value('656')
            self.shot(f'resize-to-{w}','#pwGraph')

    def window(self):
        self.graph(639)
        self.tap('#pwHide')
        self.tap('#pwStart')
        self.graph(656,False)
        expect(self.q('#pwNumbers')).to_be_hidden()
        expect(self.q('#pwClocks')).to_be_hidden()
        self.guess(752,656,'由小到大')
        self.guess(656,800,'由小到大')
        if self.w==1440:
            self.resize()
        self.tap('#pwReveal')
        self.graph(656)
        self.tap('#pwHide')
        self.guess(655,751,'还不吻合')
        self.graph(655)
        self.guess(656,752,'正确')
        self.graph(656)
        self.shot('leading-edge','#pwGraph')
        for selector,x in [('Prev',655),('Next',656),('Next',657),('End',752),('Next',753),
                           ('Prev',752),('Prev',751),('Visible',639),('Next',640)]:
            self.tap('#pw'+selector)
            self.graph(x)
        self.tap('#pwGraph [data-pos="639"]')
        self.graph(639)
        for key,x,disabled in [('End',799,'Next'),('Home',0,'Prev')]:
            self.q('#pwX').press(key)
            self.graph(x)
            expect(self.q('#pw'+disabled)).to_be_disabled()
        self.tap('#pwEnd')
        self.graph(752)
        self.tap('#pwNumbers summary')
        for selector,y in [('LastVisible',479),('V',490),('Last',524)]:
            self.tap('#pw'+selector)
            assert self.q('#pwRow').text_content()==self.ev.points['LINE',y]
            assert str(2*(y+1)) in self.q('#pwCount').text_content()
            self.graph(752)
        self.shot('trailing-edge','#pwCol')
        self.tap('#pwClocks summary')
        for selector,n in [('Enabled',2627),('Frozen',2628),('Catch',2631)]:
            self.tap('#pw'+selector)
            assert self.q('#pwEdge').text_content()==self.ev.points['EDGE',n]
        self.shot('tick','#pwTransition')
        for n in range(2619,2636):
            self.q('#pwClock').press('Home' if n==2619 else 'ArrowRight')
            assert self.q('#pwEdge').text_content()==self.ev.points['EDGE',n]
            expect(self.q('#pwTick')).to_contain_text(f'{10*n+5} ns')
        self.popup('pwRtl','vga_timing.v')
        self.popup('pwTb','window.sv')
        self.bounds()

    def startup(self):
        root=self.q('#bootStudy')
        assert root.get_attribute('data-t')=='80' and root.get_attribute('data-run')=='1'
        self.shot('boot-80','#btRuns')
        for t in TIMES:
            self.tap(f'#btTimes [data-time="{t}"]')
            if t==10:
                expect(self.q('#btExplain')).to_contain_text('色带编号')
            for i,name in enumerate(RUNS):
                selector=f'#btRuns button[data-run="{i}"]'
                self.tap(selector)
                assert root.get_attribute('data-t')==str(t) and root.get_attribute('data-run')==str(i)
                expect(self.q(selector)).to_have_attribute('aria-pressed','true')
                cmd,n,line,sample=self.ev.samples[i,t]
                body=self.q(selector).inner_text()
                for key in ('x','active','colour'):
                    assert f'{key}={sample[key].upper()}' in body,body
                assert 'col='+sample['col'] in body.lower()
                assert 'RGB '+sample['rgb'].upper() in body
                assert name in self.q('#btSelected').text_content()
                assert f'第 {n} 行' in self.q('#btSelected').text_content()
                record=self.q('#btRaw').text_content()
                assert cmd in record and f'{n}   {line}' in record,record
                if i==1:
                    expect(self.q('#btFailure')).to_be_visible()
                    context=self.q('#btFailure').inner_text()
                    assert all(marker in context for marker in ('80 ns','120 ns','ps'))
                    lines=self.ev.files[name].splitlines()
                    expected='\n'.join(f'{ln}   {s}' for ln,s in enumerate(lines,1)
                                       if s.startswith('FATAL:') or 'Time: 120000' in s)
                    assert self.q('#btError').text_content()==expected
                else:
                    expect(self.q('#btFailure')).to_be_hidden()
                if i==1 and t in (10,80):
                    self.shot('raw-'+str(t),'#btRaw')
                self.bounds()
        self.tap('#btCompare')
        assert root.get_attribute('data-t')=='80' and root.get_attribute('data-run')=='1'
        expect(self.q('#btRaw')).to_contain_text('rgb=xx')
        self.popup('btProbe','startup.v')
        self.bounds()

    def walk(self):
        self.p.goto(self.base+'#/'+VGA)
        self.ready(VGA)
        self.follow('#main',WIN)
        self.window()
        self.follow('#pulseWin',BOOT)
        self.startup()
        self.follow('#bootStudy',WIN)
        self.graph(639)
        self.follow('#main',VGA)
        self.follow('#main',BOOT)
        self.p.reload()
        self.ready(BOOT)
        expect(self.q('#btRaw')).to_contain_text('rgb=xx')
        self.follow('#main',VGA)
        print('PASS',self.w,'| cross-links | plot geometry and values | predictions | edges | 16 BOOT readings | 3 code viewers',flush=True)

    def damaged(self):
        for name,old,new in [('window.log','COL x=656 de=0 h=01','COL x=656 de=0 h=11'),
                             ('window.sv','tick<1680004','tick<1680003'),('vga_timing.v','H_VISIBLE     = 640','H_VISIBLE     = 641'),
                             ('startup.v','time==80','time==81'),('language.log','rgb=xx','rgb=ff'),
                             ('xsim-v.log','rgb=ff','rgb=xx'),('xsim-sv.log','rgb=ff','rgb=xx')]:
            raw=self.ev.files[name]
            altered=raw.replace(old,new,1)
            assert altered!=raw
            url=self.base+'api/text/'+self.ev.meta[name]['key']
            path,root=(WIN,'#pulseWin') if name in ('window.log','window.sv','vga_timing.v') else (BOOT,'#bootStudy')
            self.p.route(url,lambda r:r.fulfill(json={'text':altered}))
            self.p.goto(self.base+'#/'+path) if not self.p.url.endswith('#/'+path) else self.p.reload()
            self.ready(path,'error')
            expect(self.q(root+' [role=alert]')).to_be_visible()
            assert not self.q(root+' button,'+root+' input,'+root+' svg').count()
            self.p.unroute(url)
            self.p.reload()
            self.ready(path)
            print('PASS rejects and recovers',name,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    with site() as base, sync_playwright() as pw:
        ev=Evidence(base)
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            s=Trial(browser,base,ev,args.shots,width)
            try:
                s.walk()
                if width==1440:
                    s.damaged()
                assert not s.errors,s.errors
            except Exception:
                if args.shots:
                    s.p.screenshot(path=args.shots/f'{width}-failure.png')
                raise
            finally:
                s.ctx.close()
        browser.close()
    print('PASS isolated VGA lessons | no simulator requests')


if __name__=='__main__':
    main()
