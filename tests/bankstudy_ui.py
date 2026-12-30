"""Verify the 32-client T12 study using archived evidence and an independent stimulus reconstruction.

Run python tests/bankstudy_ui.py [--shots DIR] [--port PORT]. Requires bridge_ui.py.
Local GET only in disposable Chrome profiles. Neither command-line nor HTTP simulations.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import sys
from urllib.request import urlopen

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').exists())
sys.path.insert(0,str(ROOT/'tests'))
sys.dont_write_bytecode=True
from bridge_ui import Visit, expect, site, sync_playwright

START='lesson/sv-bank-map'
COURSE='lesson/job-bank-study'
PROJECT='project/banks'
SHORTCUTS={'32':'stride_32','33':'stride_33','5':'padded_column','Hot':'hot_bank'}
PATTERN=re.compile(r'^\| (\w+) \| (\d+) \| (\d+) \|$')
STRIDES=(2,4,8,16,32,64,128,3,17,31,33)


def bank(x,mode):
    return ((x^(x>>5)) if mode else x)&31


def reconstruct(mode):
    # The last two workloads use the same Random instance in T12. The zero-bank
    # candidate set is mode-specific even though the PRNG seed is unchanged.
    rnd=random.Random(1234)
    data={'contiguous':list(range(32))}
    for s in STRIDES:data[f'stride_{s}']=[(s*c)&4095 for c in range(32)]
    data['column_read']=[(c<<5)+5 for c in range(32)]
    data['padded_column']=[(c<<5)+c+5 for c in range(32)]
    data['random']=rnd.sample(range(4096),32)
    data['hot_bank']=rnd.sample([x for x in range(4096) if not bank(x,mode)],32)
    return data


def expected(base,metadata):
    original={}
    for key in ('inputs.json','study.md'):
        with urlopen(base+'api/text/'+metadata[key]['key'],timeout=20) as req:
            raw=json.load(req)['text'].replace('\r\n','\n')
        assert hashlib.sha256(raw.encode()).hexdigest()==metadata[key]['sha']
        original[key]=raw
    assert original['study.md']==(ROOT/'labs/banks/logs/study.md').read_text(encoding='utf8')
    assert original['inputs.json']==(ROOT/'labs/bankstudy/inputs.json').read_text(encoding='utf8')
    inputs=json.loads(original['inputs.json'])
    predicted=[reconstruct(m) for m in (0,1)]
    rows={}
    for line_no,line in enumerate(original['study.md'].splitlines(),1):
        match=PATTERN.fullmatch(line)
        if not match:continue
        key,left,right=match.groups()
        assert key not in rows
        cycles=(int(left),int(right))
        assert inputs[key]==[p[key] for p in predicted],key
        columns=[]
        for mode,batch in enumerate(inputs[key]):
            banks=[bank(x,mode) for x in batch]
            counts=[banks.count(i) for i in range(32)]
            assert max(counts)==cycles[mode]
            columns.append(counts)
        rows[key]=dict(cycles=cycles,inputs=inputs[key],columns=columns,line=line,line_no=line_no)
    assert len(rows)==16 and set(rows)==set(inputs)==set(predicted[0])
    assert [k for k,r in rows.items() if r['inputs'][0]!=r['inputs'][1]]==['hot_bank']
    assert [a[0] for a in rows['hot_bank']['inputs']]==[2176,2180]
    assert rows['stride_32']['cycles']==(32,1) and rows['stride_33']['cycles']==(1,32)
    assert rows['padded_column']['cycles']==(1,8)
    print('PASS local measured table equals API; reconstructed 16 x 2 x 32 addresses including distinct hot_bank batches',flush=True)
    return rows


class Study(Visit):
    def fit(self):
        bad=self.q('#bankStudy').evaluate("""el=>{
           const errors=[]
           if(document.documentElement.scrollWidth>innerWidth+1||el.scrollWidth>el.clientWidth+1)
             errors.push('page width')
           for(const node of el.querySelectorAll('label,button,select,summary,input,pre,p,.bsBars,section')){
             if(!node.clientWidth)continue
             const b=node.getBoundingClientRect()
             if(b.left< -1||b.right>innerWidth+1||node.scrollWidth>node.clientWidth+1)
               errors.push([node.outerHTML.slice(0,100),node.scrollWidth,node.clientWidth])
           }
           return errors
        }""")
        assert not bad,(self.width,bad[:4])

    def touch(self,sel):
        el=self.q(sel).first
        ok=el.evaluate("""e=>{
           e.scrollIntoView({block:'center',behavior:'instant'})
           const r=e.getBoundingClientRect()
           const node=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
           return [!!node&&e.contains(node),node?.outerHTML.slice(0,120)]
        }""")
        assert ok[0],(self.width,sel,ok)
        (el.tap if self.width<600 else el.click)()

    def follow(self,route):
        self.touch(f'#main a[href="#/{route}"]:visible')
        self.q(f'#main[data-route="{route}"]').wait_for()
        assert self.page.url.endswith('#/'+route)
        if route==COURSE:
            self.q('#bankStudy[data-state=ready][data-load=stride_32]').wait_for()
            expect(self.q('#bsClient')).to_have_value('1')
            expect(self.q('#bsN')).to_have_value('6')
            self.fit()

    def verify(self,key,row):
        root=self.q("#bankStudy")
        expect(root).to_have_attribute('data-load',key)
        expect(self.q('#bsLoad')).to_have_value(key)
        assert self.q('#bsLine').text_content().split(maxsplit=1)==[str(row['line_no']),row['line']]
        texts=self.q('#bsInputs p').all_inner_texts()
        assert len(texts)==2
        for mode,batch in enumerate(row['inputs']):
            assert texts[mode].endswith('、'.join(map(str,batch))),(key,mode,texts[mode])
            n=row['cycles'][mode]
            expect(self.q('#bsCycles'+str(mode))).to_contain_text(f'{n} 拍')
            values=row['columns'][mode]
            bars=self.q('#bsBars'+str(mode))
            columns=bars.evaluate("""e=>[...e.children].map(x=>[
              Number(x.dataset.load),x.getBoundingClientRect().height,
              x.getBoundingClientRect().width])""")
            assert len(columns)==32 and [a for a,_,_ in columns]==values,(key,mode)
            assert all(w>0 and (h>0)==(v>0) for v,h,w in columns),(key,mode,columns)
            busiest=self.q('#bsBusiest'+str(mode)).inner_text()
            assert f"B{values.index(n)}" in busiest and f'{n} 笔' in busiest,(key,busiest)
            assert ('最忙' if values.count(n)==1 else '并列') in busiest,busiest
            assert all(f'B{i} 有 {v} 笔' in bars.get_attribute('aria-label') for i,v in enumerate(values))
        if key=='hot_bank':
            expect(self.q('#bsPair')).to_contain_text('不同')
            expect(self.q('#bsReason')).to_contain_text('无法')
        else:
            expect(self.q('#bsPair')).to_contain_text('同一批')
            diff=row['cycles'][0]-row['cycles'][1]
            reason=self.q('#bsReason').inner_text()
            assert (('相同' in reason) if diff==0 else
                    ('异或' if diff>0 else '线性') in reason and f'{abs(diff)} 拍' in reason),(key,reason)
        # Check all 32 client-to-bar paths. Keyboard and taps on the real slider
        # are also exercised below to avoid relying only on synthetic input events.
        trace=root.evaluate("""e=>{
           const pick=e.querySelector('#bsClient')
           const output=[]
           for(let c=0;c<32;c++){
             pick.value=String(c)
             pick.dispatchEvent(new Event('input',{bubbles:true}))
             output.push([e.querySelector('#bsWhich').textContent,
               ...[0,1].map(mode=>{
                 const path=e.querySelector('#bsPaths').children[mode]
                 const nodes=[...e.querySelector('#bsBars'+mode).children]
                 return [path.querySelector('b').textContent,path.querySelector('p').textContent,
                    nodes.map((col,i)=>col.classList.contains('bsMarked')?i:-1).filter(i=>i>=0)]
               })])
           }
           return output
        }""")
        for c,(who,left,right) in enumerate(trace):
            assert who==f'C{c}'
            for mode,(title,formula,marked) in enumerate((left,right)):
                a=row['inputs'][mode][c]
                b=bank(a,mode)
                count=row['columns'][mode][b]
                assert f'字地址 {a}' in title and marked==[b],(key,mode,c,a,marked)
                assert f'B{b}' in formula and f'{count} 笔' in formula,(key,mode,c,formula)
                if mode:assert f'{a&31} XOR {(a>>5)&31}' in formula
        self.fit()

    def export(self,rows,key,n):
        linear=10+31*n
        xor=320-31*n
        ratio=self.q('#bsRatio').text_content()
        cost=self.q('#bsCost').text_content()
        assert f'步长 32 占 {n} 批' in ratio and f'步长 33 占 {10-n} 批' in ratio,ratio
        assert f'线性 {linear} 拍' in cost and f'异或 {xor} 拍' in cost,(n,cost)
        if n==5:assert '打平' in cost
        else:assert ('异或' if n>5 else '线性')+f'少用 {abs(linear-xor)} 拍' in cost
        with self.page.expect_download() as done:self.touch('#bsSave')
        d=done.value
        assert d.suggested_filename=='T12-映射评审.md',d.suggested_filename
        content=d.path().read_text(encoding='utf-8-sig')
        assert content.startswith('# ') and 'T12-映射评审.md' not in content
        for phrase in (ratio,cost,'响应端','获准','不重叠','未测','首址均为 0','labs/banks/logs/study.md',
                       self.q('#bsReason').text_content()):
            assert phrase in content,(key,n,phrase)
        selected=list(dict.fromkeys((key,'stride_32','stride_33')))
        evidence=re.findall(r'(?m)^\s*(\d+)\s+(\| \w+ \| \d+ \| \d+ \|)$',content)
        assert evidence==[(str(rows[k]['line_no']),rows[k]['line']) for k in selected],(key,evidence)
        if self.shots and self.width==320 and n in (5,6):
            self.shots.mkdir(parents=True,exist_ok=True)
            (self.shots/f'review-{key}-{n}.md').write_text(content,encoding='utf8')

    def journey(self,rows):
        self.page.goto(self.base+'#/'+START)
        self.q('#bankMap[data-state=ready]').wait_for()
        if self.width==390:
            self.tap('#header [data-action="theme"]')
            self.q('html.dark').wait_for()
        self.shot('study-entry',f'#main a[href="#/{COURSE}"]')
        self.follow(COURSE)
        self.shot('study-start','#bsLoad')
        expect(self.q('#bs5')).to_contain_text("步长 33 · 首址 5")
        expect(self.q('.bsLegend')).to_contain_text('橙色柱')
        expect(self.q('.bsLegend')).to_contain_text('0 至 32 笔')
        self.follow(PROJECT)
        self.q('#banksLab[data-state=ready]').wait_for()
        self.follow(COURSE)
        state=self.untouched()
        assert set(self.q('#bsLoad option').evaluate_all('els=>els.map(e=>e.value)'))==set(rows)
        self.touch('#bsDetails summary')
        for key,row in rows.items():
            self.q('#bsLoad').select_option(key)
            self.verify(key,row)
        self.shot('study-raw','#bsLine')
        self.touch('#bsDetails summary')
        for name,key in SHORTCUTS.items():
            self.touch('#bs'+name)
            expect(self.q('#bankStudy')).to_have_attribute('data-load',key)
            self.q('#bsClient').press('Home')
            expect(self.q('#bsWhich')).to_have_text('C0')
            self.shot('study-'+key,'#bsBars1')
            self.q('#bsClient').press('End')
            expect(self.q('#bsWhich')).to_have_text('C31')
        self.touch('#bsClient')
        assert 14<=int(self.q('#bsClient').input_value())<=17
        self.touch('#bsMix summary')
        self.q('#bsN').press('Home')
        for n in range(11):
            if n:self.q('#bsN').press('ArrowRight')
            # Change current context after editing the ratio. Detect stale exports.
            btn=('32','33','5','Hot')[n%4]
            self.touch('#bs'+btn)
            self.export(rows,SHORTCUTS[btn],n)
            if n in (5,6):self.shot('study-ratio-'+str(n),'#bsCost')
        self.fit()
        assert self.untouched()==state
        self.touch('#bankStudy a[href="#/lesson/sv-bank-map"]')
        self.q('#bankMap[data-state=ready]').wait_for()
        self.follow(COURSE)
        print(f"PASS {self.width}px lesson, project and return, 16 loads x 32 clients x 2 modes, 11 ratios with 11 exports",flush=True)

    def reject(self,metadata,label,file,edit):
        url=self.base+'api/text/'+metadata[file]['key']
        changed=[]
        def spoil(route):
            assert route.request.method=='GET'
            response=route.fetch()
            data=response.json()
            old=data['text']
            data['text']=edit(old)
            assert old!=data['text']
            changed.append(1)
            route.fulfill(response=response,json=data)
        self.page.route(url,spoil)
        self.page.goto(self.base+'#/'+COURSE)
        self.q('#bankStudy[data-state=error]').wait_for()
        assert changed
        expect(self.q('#bankStudy [role=alert]')).to_be_visible()
        assert not self.q('#bankStudy :is(select,button,input,details)').count()
        expect(self.q('#quiz')).to_be_visible()
        if self.shots and label=='truncated':self.shot('study-missing','#bankStudy')
        self.page.unroute(url,spoil)
        self.page.reload()
        self.q('#bankStudy[data-state=ready][data-load=stride_32]').wait_for()
        self.touch('#bs33')
        expect(self.q('#bsCycles1')).to_contain_text('32 拍')
        self.fit()
        print('PASS rejected',label,'and recovered on clean reload',flush=True)


def run(base,shots):
    with urlopen(base+'api/library',timeout=20) as req:metadata=json.load(req)['bankStudy']
    rows=expected(base,metadata)
    corrupt=(
        ('truncated','study.md',lambda s:s.split('| hot_bank |')[0]),
        ('wrong measured value','study.md',lambda s:s.replace('| stride_32 | 32 | 1 |','| stride_32 | 32 | 2 |')),
        ('equal peaks but modified addresses','inputs.json',lambda s:s.replace('[[0,1,2,3,4','[[0,2,1,3,4',1)),
        ('hot-bank mismatch','inputs.json',lambda s:s.replace('2180,','2176,',1)))
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in (320,390,1440):
            v=Study(browser,base,width,shots,errors)
            try:v.journey(rows)
            finally:v.ctx.close()
        for case in corrupt:
            v=Study(browser,base,320,shots,errors)
            try:v.reject(metadata,*case)
            finally:v.ctx.close()
        browser.close()
    assert not errors,errors
    print("PASS T12 review and evidence integrity; no simulation")


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
