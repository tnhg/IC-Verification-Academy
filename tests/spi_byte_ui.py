"""SPI classroom. Check both archived signals and page interactions without running a simulator.

python -B tests/spi_byte_ui.py [--shots DIR] [--port PORT]
The default starts a disposable GET-only server. Each screen size starts with empty browser storage.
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

LAB=ROOT/'research/round29/spi-byte'
LOG=LAB/'logs'
PROJECT='project/spi-master'
LESSON='lesson/spi-echo'
WORK='core/1/4'
DRAFT='原题 C1 的预测是 1100 0001。另用独立探针复核最高位。'


def get(url):
    with urlopen(url,timeout=25) as r:
        return json.load(r)


def changes(raw):
    assert re.search(r'\$timescale\s+1ps\s+\$end',raw)
    ids={}
    now={}
    ps=None
    for s in raw.splitlines():
        if s.startswith('$var '):
            _,_,_,token,name,*rest=s.split()
            ids.setdefault(token,name)
        elif s.startswith('#'):
            if ps is not None:
                yield ps,now.copy()
            ps=int(s[1:])
        elif ps is not None and s:
            if s[0]=='b':
                val,token=s[1:].split()
            elif s[0] in '01xz':
                val,token=s[0],s[1:]
            else:continue
            now[ids[token]]=val
    if ps is not None:
        yield ps,now.copy()


def vcd_frames(raw):
    """Observe actual acceptance, sample edges, and the returned byte from the archived VCD."""
    prev={}
    active=False
    frames=[]
    for ps,row in changes(raw):
        if prev.get('r_Clk')=='0' and row['r_Clk']=='1':
            if prev['r_Master_TX_DV']=='1' and prev['w_Master_TX_Ready']=='1':
                assert not active and ps%1000==0
                active=True
                accept=ps//1000
                tx=int(prev['r_Master_TX_Byte'],2)
                samples=[]
                bits=''
        if active and prev.get('w_SPI_Clk')=='0' and row['w_SPI_Clk']=='1':
            assert row['w_SPI_MOSI']==prev['w_SPI_MOSI'] and ps%1000==0
            samples.append(ps//1000)
            bits+=row['w_SPI_MOSI']
        if prev.get('r_Master_RX_DV')=='0' and row['r_Master_RX_DV']=='1':
            assert active and len(bits)==8 and ps==samples[-1]*1000
            rx=int(row['r_Master_RX_Byte'],2)
            assert tx==int(bits,2)==rx
            frames.append(f"FRAME {len(frames)+1} accept={accept} tx={tx:02x} samples={','.join(map(str,samples))} "
                          f'bits={bits} dv={ps//1000} rx={rx:02x}')
            active=False
        prev=row
    assert not active and len(frames)==3
    return frames


def evidence(base,db):
    pins=json.loads((LAB/'evidence.json').read_text('utf-8'))
    for name,digest in pins.items():
        assert sha256((LOG/name).read_bytes()).hexdigest()==digest,name
    meta=db['spiByte']
    assert set(meta)=={'all.log','original.log','label.log','ports.log','probe.sv'}
    assert len({f['key'] for f in meta.values()})==5
    docs={}
    for name,entry in meta.items():
        path=LAB/name if name=='probe.sv' else LOG/name
        docs[name]=path.read_text('utf-8')
        assert get(base+'api/text/'+entry['key'])['text']==docs[name]
        assert sha256(docs[name].encode()).hexdigest()==entry['sha']
    frames={}
    for n,line in enumerate(docs['all.log'].splitlines(),1):
        if not line.startswith('BYTE '):continue
        row=dict(part.split('=') for part in line.split()[1:])
        mode=int(row['mode'])
        byte=int(row['tx'],16)
        assert mode in range(4) and (mode,byte) not in frames and re.fullmatch('[01]{16}',row['pins'])
        chosen=row['pins'][mode%2::2]
        assert chosen==row['bits']==format(byte,'08b') and row['rx']==row['tx']
        assert int(row['sample1'])==int(row['edge1'])+40*(mode%2)
        assert int(row['sample1'])+7*80==int(row['last'])==int(row['dv'])
        frames[mode,byte]=dict(row,original=f'all.log · L{n}\n'+line)
    assert set(frames)=={(m,n) for m in range(4) for n in range(256)}
    outputs=[]
    log=docs['ports.log'].splitlines()
    for case,value in [('original','c1'),('label','41')]:
        vcd=case+'.vcd'
        traces=vcd_frames((LOG/vcd).read_text('utf-8'))
        outputs.extend([vcd,*traces])
        assert 'accept=86 tx='+value+' samples=122,154,186,218,250,282,314,346' in traces[0]
        assert 'dv=346 rx='+value in traces[0]
        lines=docs[case+'.log'].splitlines()
        i=next(i for i,x in enumerate(lines) if x.startswith('Sent out '))
        j=log.index(vcd)+1
        assert lines[i]=='Sent out 0xC1, Received 0x'+value
        docs[case+'_witness']=f'{case}.log · L{i+1}\n{lines[i]}\n{vcd} → ports.log · L{j+1}\n{traces[0]}'
    assert log==outputs
    print('PASS archived data: 1024 frames, five HTTP texts and six independent VCD decodes',flush=True)
    return frames,docs


class Student(Session):
    def enter(self,path):
        self.p.goto(self.base+'#/'+path)
        self.ready(path)
        self.loaded()

    def loaded(self):
        expect(self.q('#spiByte')).to_have_attribute('data-state','ready')
        self.view=self.q('#spiByte')
        self.cold(3,0xc1)
        expect(self.q('#sbHint')).to_contain_text('不会修改项目')
        expect(self.q('#sbStale summary')).to_be_visible()
        expect(self.q('#sbWitness')).to_be_hidden()

    def snap(self,name,at):
        self.q(at).evaluate("e=>e.scrollIntoView({block:'center'})")
        self.shot(name)

    def clean(self):
        assert not self.errors,self.errors
        overflow=self.p.evaluate("""() => {
          let b=document.querySelector('#spiByte');
          return [document.documentElement,b,...b.querySelectorAll('button, select, form, details[open], pre, #sbSample')]
            .filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+2)
            .map(e=>[e.id||e.tagName,e.clientWidth,e.scrollWidth]);
        }""")
        assert not overflow,(self.w,overflow)
        progress=self.stored()
        for table in ('ran','diagnosed','done','wrong'):
            for value in ('spi-master','spi-echo'):
                assert not progress.get(table,{}).get(value),(table,value)

    def cold(self,mode,tx):
        expect(self.q('#spiByte')).to_have_attribute('data-tx',format(tx,'02X'))
        expect(self.q('#spiByte')).to_have_attribute('data-mode',str(mode))
        expect(self.q('#sbGuess')).to_have_value('')
        expect(self.q('#sbResult')).to_have_text('')
        expect(self.q('#sbFrame')).to_be_hidden()
        assert self.q('#spiByte').get_attribute('data-checked') is None
        assert self.q('#spiByte').get_attribute('data-sample') is None
        assert not self.q('#sbEdges [data-pos]').count()
        assert self.q('#sbLine').text_content()==''
        assert self.q('#sbMode').input_value()==str(mode)
        assert self.q('#sbTx [data-tx]').evaluate_all(
            'xs=>xs.map(x=>[x.dataset.tx,x.querySelector("b").textContent,x.getAttribute("aria-pressed")])'
        )==[[str(7-i),v,str(v=='1').lower()] for i,v in enumerate(format(tx,'08b'))]
        self.clean()

    def check_frame(self,m,byte,all_edges=False):
        row=self.frames[m,byte]
        assert self.q('#sbLine').text_content()==row['original']
        assert self.q('#sbEdges [data-pos]').count()==8
        assert self.q('#sbEdges i').all_text_contents()==list(row['pins'])
        assert self.q('#sbEdges i[data-take=true]').all_text_contents()==list(row['bits'])
        assert self.q('#sbEdges b').all_text_contents()==list(row['bits'])
        assert self.q('#sbEdges i').evaluate_all('xs=>xs.map(x=>x.dataset.take)')==[
            str(i%2==m%2).lower() for i in range(16)]
        expect(self.q('#sbRule')).to_contain_text(f'空闲为 {m>>1}')
        expect(self.q('#sbRule')).to_contain_text(f'取第 {1+m%2} 次')
        for key in ['accept','dv']:
            expect(self.q('#sbWire')).to_contain_text(row[key]+' ns')
        direction='上升沿' if m in (0,3) else '下降沿'
        for i in (range(8) if all_edges else (0,7)):
            self.tap(f'#sbEdges [data-pos="{i}"]')
            expect(self.view).to_have_attribute('data-sample',str(i+1))
            selected=self.q('#sbEdges button[aria-pressed="true"]')
            expect(selected).to_have_attribute('data-pos',str(i))
            at=int(row['edge1'])+40*(2*i+m%2)
            for phrase in [f'第 {i+1} 次采样', f'第 {2*i+1+m%2} 次跳变', f'{at} ns',direction,
                           '读到 '+row['bits'][i],f'放入第 {7-i} 位']:
                expect(self.q('#sbSample')).to_contain_text(phrase)
        self.clean()

    def witness(self):
        self.tap('#sbStale summary')
        assert "SendSingleByte(8'h41)" in self.q('#sbStale').inner_text()
        for proof,why in [('print','写死'),('end','结束'),('pins','接收值来自变量')]:
            self.tap(f'#sbStale [data-proof="{proof}"]')
            expect(self.q('#sbWhy')).to_contain_text(why)
            if proof!='pins':expect(self.q('#sbWitness')).to_be_hidden()
        expect(self.q('#sbWitness')).to_be_visible()
        assert self.q('#sbOld').text_content()==self.docs['original_witness']
        assert self.q('#sbNew').text_content()==self.docs['label_witness']
        self.snap('two-waves','#sbWitness')
        self.clean()
        self.tap('#sbStale [data-proof="print"]')
        expect(self.q('#sbWitness')).to_be_hidden()
        self.tap('#sbStale summary')

    def keyboard(self):
        field=self.q('#sbGuess')
        form=self.q('#sbForm')
        expect(self.q('#toast')).to_have_css('opacity','0')
        assert '0x' not in form.inner_text().lower()
        self.snap('change','#sbTx')
        if self.mobile:
            original=self.p.viewport_size
            self.tap('#sbGuess')
            self.p.set_viewport_size({'width':self.w,'height':320})
            field.fill('0x41')
            form.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            self.shot('keyboard')
            data=field.evaluate("""e=>({
              font:getComputedStyle(e).fontSize,scroll:e.scrollWidth,client:e.clientWidth,
              box:[e,document.querySelector('#sbCheck')].map(x=>{
                let {left,top,width,height}=x.getBoundingClientRect();
                return [left,top,width,height,document.elementFromPoint(left+width/2,top+height/2)===x]
              })})""")
            print('mobile input',self.w,data,flush=True)
            assert all(inside and y>=0 and y+h<=320 for x,y,w,h,inside in data['box'])
            assert data['scroll']<=data['client']+1,data
            assert float(data['font'][:-2])>=16
            field.press('Enter')
            expect(self.view).to_have_attribute('data-checked','right')
            self.clean()
            self.q('#sbResult').scroll_into_view_if_needed()
            expect(self.q('#sbResult')).to_be_in_viewport(ratio=.97)
            self.shot('keyboard-feedback')
            self.p.set_viewport_size(original)
        else:
            field.focus()
            field.press('Tab')
            expect(self.q('#sbCheck')).to_be_focused()
            field.fill('41')
            field.press('Enter')
            expect(self.view).to_have_attribute('data-checked','right')


    def guess(self,value,answer,fragment='',enter=False):
        field=self.q('#sbGuess')
        field.fill(value)
        expect(self.q('#sbFrame')).to_be_hidden()
        if enter:field.press('Enter')
        else:self.tap('#sbCheck')
        if answer=='invalid':
            expect(field).to_have_value(value)
            expect(self.q('#sbFrame')).to_be_hidden()
            expect(self.q('#sbResult')).to_contain_text('请填两位')
            expect(field).to_be_focused()
            assert self.view.get_attribute('data-checked') is None
            return
        expect(self.view).to_have_attribute('data-checked',answer)
        expect(self.q('#sbResult')).to_have_attribute('data-ok',str(answer=='right').lower())
        expect(self.q('#sbResult')).to_contain_text('预测 '+format(int(value,16),'02X'))
        if fragment:expect(self.q('#sbResult')).to_contain_text(fragment)
        expect(self.q('#sbFrame')).to_be_visible()
        self.clean()

    def work(self):
        self.link('core')
        self.link('core/1/1')
        self.link(WORK)
        self.q('#coDraft').fill(DRAFT)
        self.tap('[data-core="pin:55"]')
        expect(self.q('#coPins')).to_contain_text('L55')
        self.tap('#main a[href^="#/project/spi-master/core-1-4"]')
        self.ready(PROJECT)
        self.loaded()
        self.tap('[data-action="goSpiByte"]')
        expect(self.view).to_be_in_viewport()
        self.tap('#sbTx [data-tx="7"]')
        self.cold(3,0x41)
        self.keyboard()
        self.check_frame(3,0x41,True)
        for bad in ('','1','gg','ffa','0x4','0xc1ff','0x410'):
            self.guess(bad,'invalid')
        self.snap('overlong','#sbForm')
        for bad,fragment,where in [('C1','改动前','1'),('82','倒过来','1'),
                                   ('14','交换','2'),('40','第 8 次采样','8')]:
            self.guess(bad,'retry',fragment)
            expect(self.view).to_have_attribute('data-sample',where)
        self.snap('wrong','#sbResult')
        self.guess('41','right')
        self.tap('#sbLog summary')
        expect(self.q('#sbLine')).to_be_visible()
        self.snap('evidence','#sbLine')
        self.clean()
        self.tap('#sbFrame details:has(#sbCode) summary')
        assert self.q('#sbCode').text_content()==self.docs['probe.sv']
        self.tap('#sbFrame details:has(#sbCode) summary')
        for mode in (0,1,2,3):
            self.q('#sbMode').select_option(str(mode))
            self.cold(mode,0x41)
            assert not self.q('#sbLog').evaluate('e=>e.open')
            self.guess('41','right',enter=True)
            self.check_frame(mode,0x41,all_edges=self.w==1440)
        self.snap('samples','#sbEdges')
        for action,tx,guess in [('Base',0xc1,'0xc1'),('Clear',0,'00'),('Mirror',0x81,'81')]:
            self.tap('#sb'+action)
            self.cold(3,tx)
            self.guess(guess,'right','倒过来' if tx!=0xc1 else '')
            self.check_frame(3,tx)
        self.tap('#sbBase')
        for b in range(8):
            self.tap(f'#sbTx [data-tx="{b}"]')
            self.cold(3,0xc1^(1<<b))
            if b==0:
                self.guess('c0','right')
                self.check_frame(3,0xc0)
            self.tap(f'#sbTx [data-tx="{b}"]')
        self.witness()
        self.tap('#coBack a')
        self.ready(WORK)
        expect(self.q('#coDraft')).to_have_value(DRAFT)
        expect(self.q('#coPins')).to_contain_text('L55')
        print('PASS',self.w,'core/1/4, feedback, modes, VCD evidence, original draft and pin',flush=True)

    def lesson(self):
        self.enter(LESSON)
        expect(self.q('#main h1')).to_contain_text('改掉第一位')
        expect(self.q('#main')).to_contain_text('主时钟周期为 10 ns')
        expect(self.q('#main')).to_contain_text('主时钟周期为 4 ns')
        self.tap('#sbMirror')
        self.guess('81','right','倒过来')
        self.check_frame(3,0x81)
        assert not self.q('#coBack').count()
        self.snap('lesson','#sbEdges')
        self.enter(PROJECT)
        self.guess('c1','right')
        self.check_frame(3,0xc1)
        assert not self.q('#coBack').count()
        print('PASS',self.w,LESSON,'and bare project',flush=True)

    def damage(self):
        edits={'all.log':('bits=01000001','bits=01000000'),
               'ports.log':('tx=41','tx=c1'),
               'label.log':('Received 0x41','Received 0xc1'),
               'original.log':('Received 0xc1','Received 0x41'),
               'probe.sv':('tx[7-samples]','tx[samples]')}
        for name,(before,after) in edits.items():
            key=self.db['spiByte'][name]['key']
            target=self.base+'api/text/'+key
            damaged=self.docs[name].replace(before,after,1)
            assert damaged!=self.docs[name]
            hit=[]
            def fake(route):
                assert route.request.method=='GET'
                hit.append(1)
                route.fulfill(json={'text':damaged})
            self.p.route(target,fake)
            self.home()
            self.p.goto(self.base+'#/'+PROJECT)
            self.ready(PROJECT)
            expect(self.q('#spiByte')).to_have_attribute('data-state','error')
            assert hit and not self.q('#spiByte button, #sbForm, #sbFrame').count()
            expect(self.q('#spiByte [role="alert"]')).to_contain_text('归档')
            self.snap('damaged-'+name,'#spiByte')
            self.p.unroute(target,fake)
            self.home()
            self.enter(PROJECT)
            self.guess('c1','right')
            print('PASS altered and restored',name,flush=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--shots',type=Path)
    ap.add_argument('--port',type=int)
    ap.add_argument('--project-only',action='store_true',help='omit paired lesson while it is under construction')
    ap.add_argument('--width',type=int,choices=[320,390,1440])
    args=ap.parse_args()
    args.preview=None
    if args.shots:args.shots.mkdir(exist_ok=True,parents=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base,sync_playwright() as pw:
        db=get(base+'api/library')
        frames,docs=evidence(base,db)
        browser=pw.chromium.launch(channel='chrome')
        try:
            for width in ([args.width] if args.width else (320,390,1440)):
                s=Student(browser,base,db,width,args)
                s.frames,s.docs=frames,docs
                try:
                    s.work()
                    if not args.project_only:s.lesson()
                    if width==390:s.damage()
                    assert not s.errors,s.errors
                except Exception:
                    print('ERROR route',s.p.url,s.errors,flush=True)
                    s.shot('error')
                    raise
                finally:
                    s.ctx.close()
        finally:
            browser.close()


if __name__=='__main__':
    main()
