"""Read all twelve ALU classroom archives and exercise the handoff. No simulation.

Run python tests/aluprobe_ui.py [--shots DIR] [--port PORT]. Keep bridge_ui.py alongside.
Browser URLs are read-only. A separate browser intercepts /api/run in memory without forwarding.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen
sys.dont_write_bytecode=True
from bridge_ui import Visit, site, expect, sync_playwright

ROUTE='lesson/job-alu-probe'
# First command a,b; failing command ordinal, a,b; failure time / ns.
SIGNATURES={
    ('add_test','base'):     (206,198,1,206,198,55),
    ('add_test','inline'):   (206,198,1,206,198,55),
    ('add_test','side'):     (109,107,1,109,107,55),
    ('random_test','base'):  (125,124,2,227,145,85),
    ('random_test','inline'):(125,124,2,227,145,85),
    ('random_test','side'):  (247,109,1,247,109,55)
}
ANSWERS=(1,2,0)
MANUAL="保留自己的诊断，先核对测试名。"
ABSENT="操作数未打印"


def numbered(s):
    return "\n".join(f"L{i}  {line}" for i,line in enumerate(s.rstrip().splitlines(),1))


def extract(base,metadata):
    result={}
    assert len(metadata)==20
    for path,data in metadata.items():
        with urlopen(base+"api/text/"+data["key"],timeout=20) as request:
            raw=json.load(request)["text"].replace("\r\n","\n")
        assert sha256(raw.encode()).hexdigest()==data["sha"],path
        result[path]=raw
    return result


class Probe(Visit):
    def arrive(self,weekly=False):
        target=ROUTE+("/week-7" if weekly else "")
        self.page.goto(self.base+"#/"+target)
        self.q(f'#main[data-route="{ROUTE}"]').wait_for()
        if self.damage:
            self.q('#aluProbe[data-state=error]').wait_for()
            assert self.changed
            expect(self.q('#aluProbe [role=alert]')).to_be_visible()
            assert not self.q('#aluProbe :is(button,a,details)').count()
            return
        self.q('#aluProbe[data-state=ready][data-test=add_test][data-mode=base]').wait_for()
        expect(self.q('#apAdd')).to_be_disabled()
        assert not self.q('#aluProbe details[open]').count()
        expect(self.q('#aluProbe a[href*="debug/uvm-alu"]')).to_have_attribute(
            "href","#/debug/uvm-alu"+("/week-7" if weekly else ""))
        if weekly:expect(self.q("#weekBack a")).to_have_attribute("href","#/weeks/7")
        self.fit()

    def fit(self):
        bad=self.q("#aluProbe").evaluate("""lab=>{
          const bad=[]
          if(document.documentElement.scrollWidth>innerWidth+1) bad.push('viewport')
          for (const e of lab.querySelectorAll('article,h2,h3,fieldset,legend,button,summary,a,small,#apRuns,#apBuilds')){
            if(!e.clientWidth)continue
            const rect=e.getBoundingClientRect()
            if(rect.left< -1 || rect.right>innerWidth+1 || e.scrollWidth>e.clientWidth+1)bad.push([e.outerHTML.slice(0,100),e.scrollWidth,e.clientWidth])
          }
          return bad
        }""")
        assert not bad,(self.width,bad[:4])

    def touch(self,sel):
        e=self.q(sel)
        result=e.evaluate("""e=>{
            e.scrollIntoView({block:'center',behavior:'instant'})
            const rect=e.getBoundingClientRect()
            const top=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2)
            return [!!top&&e.contains(top),top?.outerHTML.slice(0,110)]
        }""")
        assert result[0],(self.width,sel,result[1])
        self.tap(sel)

    def storage(self):
        return self.page.evaluate('()=>JSON.parse(localStorage.getItem("ic-academy.v1")||"{}")')

    def one(self,test,mode,originals,shot=False):
        a0,b0,j,a,b,when=SIGNATURES[test,mode]
        want,got=(f'{a+b:04X}',f'{a-b:04X}')
        self.touch(f'[data-ap-mode="{mode}"]')
        self.q(f'#aluProbe[data-test="{test}"][data-mode="{mode}"][data-index="{j}"]').wait_for()
        expect(self.q('[data-ap-test][aria-pressed=true]')).to_have_attribute('data-ap-test',test)
        expect(self.q('[data-ap-mode][aria-pressed=true]')).to_have_attribute('data-ap-mode',mode)
        scope=self.q('#apScope').inner_text()
        assert '第一笔输入' in scope and '最先出错' in scope
        for other in ('base','inline','side'):
            card=self.q(f'[data-ap-mode="{other}"]')
            x,y,n,*_=SIGNATURES[test,other]
            expect(card).to_contain_text(f'{x} · {y}')
            expect(card).to_contain_text(f'第 {n} 笔')
        cards=self.q('#apRuns article')
        assert cards.count()==2
        for k,kind in enumerate(('normal','fault')):
            entry=cards.nth(k)
            path=f"logs/{mode}.{kind}.{test}.log"
            raw=originals[path].splitlines()
            assert f'ALU_TRACE sample=1 a={a0} b={b0} ' in originals[f'logs/{mode}.normal.{test}.log']
            expect(entry).to_contain_text(path)
            expect(entry).to_contain_text(f'第 {j} 笔')
            expect(entry.locator('h3')).to_have_text(ABSENT if k and mode=='base' else f'{a} · {b}')
            expect(entry.locator('.apValue b')).to_have_text('0x'+(got if k else want))
            expect(entry.locator('.apValue span')).to_contain_text(str(a-b if k else a+b))
            snippet=entry.locator("pre").text_content()
            expect(entry).to_contain_text("可滚动查看")
            assert snippet.endswith(f"L{len(raw)}  EXIT 0"),(path,snippet[-30:])
            entry.locator("pre").evaluate("e=>e.scrollTop=e.scrollHeight")
            assert entry.locator("pre").evaluate("e=>e.clientHeight+e.scrollTop>=e.scrollHeight-1")
            for line in snippet.splitlines():
                ref,body=line.split('  ',1)
                assert body==raw[int(ref[1:])-1],(path,line)
            assert 'Running test '+test+'...' in snippet and 'ALU_CHECK n=' in snippet
            assert f'pending={k}' in snippet
            if k:
                assert f"Fatal: PROBE_FAIL expected {want.lower()} got {got.lower()}" in snippet
                assert f"Time: {when} ns" in snippet
                assert f"ALU_CHECK n={j-1} add=1" in snippet
                if j==2:assert 'sample=1 a=125 b=124 result=1' in snippet
            else:
                assert f"sample={j} a={a} b={b} result={a+b}" in snippet
                assert 'n=10000' in snippet and 'PROBE_FAIL' not in snippet
            if mode!='base':
                prefix='PIN' if mode=='side' else 'AT'
                assert f'{prefix}_REQ ns={when-10} id={j} op=0 a={a} b={b}' in snippet
                assert f'{prefix}_RES ns={when-(5 if mode=="side" else 0)} id={j} done=1' in snippet
            elif k:
                assert f'a={a} b={b}' not in snippet
        insight=self.q("#apInsight").inner_text()
        assert f"{a} + {b} = {a+b}" in insight and "EXIT 0" in insight
        if mode=='base':assert "推算" in insight
        if shot:self.shot(f"{test}-{mode}","#apInsight")
        self.touch('#apCode > summary')
        source='trace.sv' if mode=='side' else 'inline.sv'
        assert self.q('#apCode pre').text_content()==numbered(originals[source])
        self.fit()
        self.touch('#apCode > summary')
        self.touch('#apAll > summary')
        blocks=self.q('#apAll pre').all_text_contents()
        assert blocks==[numbered(originals[f'logs/{mode}.{kind}.{part}.log'])
                        for kind in ('normal','fault') for part in (test,'build')]
        self.fit()
        self.touch('#apAll > summary')

    def download(self,originals):
        with self.page.expect_download() as result:self.touch('#apExport')
        d=result.value
        assert d.suggested_filename.endswith('.md')
        md=d.path().read_text(encoding='utf-8-sig')
        rows=[line for line in md.splitlines() if re.match(r'^\| (add_test|random_test) ',line)]
        assert len(rows)==6
        for (test,mode),(x,y,j,a,b,_) in SIGNATURES.items():
            path=f"logs/{mode}.fault.{test}.log"
            n=next(i for i,s in enumerate(originals[path].splitlines(),1) if s.startswith('Fatal: PROBE_FAIL'))
            line=next(s for s in rows if path in s)
            assert line.startswith('| '+test+' |')
            assert f'| {x} 和 {y} | {j} | 0x{a+b:04X} | 0x{a-b:04X} |' in line
            assert f'{path} L{n} ' in line
        return md

    def handoff(self,originals):
        self.shot("questions",".apTasks fieldset:first-of-type")
        expect(self.q('.apTasks legend').first).to_contain_text("add_test")
        before=self.storage()
        for i,correct in enumerate(ANSWERS):
            for wrong in range(3):
                if wrong==correct:continue
                self.touch(f'[data-ap-choice="{i}-{wrong}"]')
                expect(self.q(f"#apHint{i}")).to_have_attribute('data-result','retry')
                expect(self.q('#apAdd')).to_be_disabled()
            self.touch(f'[data-ap-choice="{i}-{correct}"]')
            expect(self.q(f"#apHint{i}")).to_have_attribute('data-result','right')
            expect(self.q(f'[data-ap-choice="{i}-{correct}"]')).to_have_attribute("aria-pressed","true")
            expect(self.q("#apState")).to_contain_text(f"{i+1} / 3")
        expect(self.q('#apAdd')).to_be_enabled()
        self.touch('[data-ap-choice="1-0"]')
        expect(self.q('#apAdd')).to_be_disabled()
        self.touch('[data-ap-choice="1-2"]')
        expect(self.q('#apAdd')).to_be_enabled()
        md=self.download(originals)
        self.touch('#apAdd')
        expect(self.q("#apState")).to_contain_text("已追加")
        self.touch('#apAdd')
        expect(self.q("#apState")).to_contain_text("未重复")
        after=self.storage()
        for key in ('ticketDrafts','predict','done','ran','works','checks','diagnosed','wrong'):
            assert before.get(key)==after.get(key),(key,before.get(key),after.get(key))
        note=after['analysis']['uvm-alu']
        assert note.startswith(MANUAL+'\n\n')
        note_body=note.split('\n\n',1)[1]
        assert md.endswith(note_body) and note_body.count('AT_REQ ns=45')==1
        assert "labs/uvm/faults/alu.fault.log L95" in note_body
        assert "labs/aluprobe/logs/inline.fault.add_test.log" in note_body
        assert "a=206 b=198" in note_body and "pending=1" in note_body
        assert "PIN_REQ" not in note_body and "random_test" not in note_body
        self.fit()
        self.shot("handoff","#apState")
        self.touch('#aluProbe a[href*="debug/uvm-alu"]')
        expect(self.q("#diagnosis")).to_have_value(note)
        expect(self.q("#ticketLab")).to_have_attribute('data-state','locked')
        self.page.reload()
        expect(self.q("#diagnosis")).to_have_value(note)

    def inspect(self,originals):
        self.page.goto(self.base+"#/debug/uvm-alu")
        self.q("#diagnosis").fill(MANUAL)
        self.arrive(weekly=self.width!=1440)
        self.shot("start","#apBuilds")
        for test in ("add_test","random_test"):
            self.touch(f'[data-ap-test="{test}"]')
            for mode in ('base','inline','side'):
                self.one(test,mode,originals,shot=True)
        self.handoff(originals)
        self.arrive()
        expect(self.q('#apAdd')).to_be_disabled()
        if self.width==320:
            value='保'*5920
            self.page.goto(self.base+"#/debug/uvm-alu")
            self.q("#diagnosis").fill(value)
            self.arrive()
            for i,a in enumerate(ANSWERS):self.touch(f'[data-ap-choice="{i}-{a}"]')
            self.touch('#apAdd')
            expect(self.q('#apState')).to_contain_text("空间不足")
            assert self.storage()['analysis']['uvm-alu']==value
        print(f"PASS {self.width}px six pairs, all excerpts/source, questions, Markdown, handoff and isolated progress",flush=True)

    def mock_receipts(self,db):
        # Never use route.fetch on /api/run. The service itself also rejects all POSTs.
        calls=[]
        self.page.route(self.base+"api/library",lambda route:route.fulfill(json={**db,'xsim':True}))
        raw=[line for line in (Path(__file__).resolve().parents[1]/'research/acceptance/v22-alu-api.log').read_text('utf8').splitlines() if line]
        payload='\n'.join(raw[raw.index("add_test"):])
        assert payload.count('AT_REQ ns=75 id=2 op=0 a=227 b=145')==2
        def deny_live(route):
            calls.append(route.request.post_data_json)
            if len(calls)==1:route.fulfill(status=409,json={"error":"SIMULATOR_BUSY_TEST"})
            elif len(calls)==3:route.fulfill(status=200,json={"output":payload.replace('a=227 b=145','a=227 b=144',1)})
            elif len(calls)==4:route.fulfill(status=200,json={"output":payload})
            else:route.fulfill(status=200,json={"output":"PASS 6 builds | 12 ALU UVM runs | 6 negative controls | confirmed command and return timing"})
        self.page.route(self.base+"api/run",deny_live)
        self.arrive()
        self.touch("#apLive > summary")
        before=self.untouched()
        for n,marker in enumerate(("SIMULATOR_BUSY_TEST","Invalid ALU observation","Invalid ALU observation","本机已复核 12 场仿真"),1):
            self.touch('#apRun')
            if n<4:expect(self.q('#apReceipt')).to_contain_text("未完成")
            expect(self.q('#apReceipt')).to_contain_text(marker)
            expect(self.q('#apRun')).to_be_enabled()
            assert len(calls)==n and calls[-1]=={"id":"aluprobe-compare","fault":False}
            assert before==self.untouched()
        print('PASS rejected busy, header-only and wrong operand, accepted archived full receipt, zero POST forwarded',flush=True)


def run(base,shots):
    with urlopen(base+"api/library",timeout=20) as req:db=json.load(req)
    files=db['aluProbe']
    originals=extract(base,files)
    damage=(
        ('wrong-test','logs/base.normal.random_test.log','Running test random_test','Running test add_test'),
        ('operation','logs/inline.fault.add_test.log','a=206','a=207'),
        ('timing','logs/side.fault.random_test.log','ns=50','ns=55'),
        ('truncated','logs/inline.normal.build.log','EXIT 0',''),
        ('code','trace.sv','negedge','posedge'),
        ('inline','inline.sv','n++;','n--;')
    )
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in (320,390,1440):
            v=Probe(browser,base,width,shots,errors)
            try:v.inspect(originals)
            finally:v.ctx.close()
        for i,(name,path,old,new) in enumerate(damage):
            assert old in originals[path],path
            v=Probe(browser,base,320,shots,errors,(files[path]["key"],lambda s:s.replace(old,new,1)))
            try:
                v.arrive()
                if i==0:v.shot('invalid-alu','#aluProbe')
                print("PASS refused",name,flush=True)
            finally:v.ctx.close()
        v=Probe(browser,base,390,shots,errors)
        try:v.mock_receipts(db)
        finally:v.ctx.close()
        browser.close()
    assert not errors,errors
    print("PASS ALU probe archives, no simulation")


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
