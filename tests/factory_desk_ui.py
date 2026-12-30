"""Check the introductory factory repair lesson and follow real evidence links, without simulation.

Run python tests/factory_desk_ui.py [--shots DIR] [--port PORT].
While developing, --preview DIR serves DIR/factoryDesk.js and DIR/factoryDesk.css through
an in-memory browser route over the current startup script. No repository assets are changed.
"""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen
ROOT=next(d for d in Path(__file__).resolve().parents if (d/'server.py').exists())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from bridge_ui import Visit, site, expect, sync_playwright

TARGET='lesson/uvm-factory'
CASES=['fac-type','fac-path','fac-order']
EXPECTED=[[['2','9','9'],['2','2','9']],[['9','18','9'],['9','9','9']],[['9','18','5'],['9','5','5']]]


def preview(page,base,folder):
    if not folder:return
    app=(ROOT/'web/app.js').read_text(encoding='utf8')
    html=(ROOT/'web/index.html').read_text(encoding='utf8')
    if 'factoryDesk.js' not in app:
        marker=" (x.id==='edge'?edgeWidget(ic,true):'')+"
        assert app.count(marker)==1
        app="import {factoryDesk} from './factoryDesk.js'\n"+app.replace(
            marker," (x.id==='uvm-factory'?factoryDesk(db,{text,esc,ic,link}):'')+\n"+marker)
    if 'factoryDesk.css' not in html:
        html=html.replace('</head>','<link rel="stylesheet" href="/factoryDesk.css"></head>')
    docs={'':('text/html',html),'app.js':('text/javascript',app)}
    for ext,mime in [('js','text/javascript'),('css','text/css')]:
        path='factoryDesk.'+ext
        docs[path]=(mime,(folder/path).read_text(encoding='utf8'))
    def local(route):
        assert route.request.method=='GET'
        kind,data=docs[route.request.url[len(base):]]
        return route.fulfill(status=200,content_type=kind+'; charset=utf-8',body=data)
    for file in docs:page.route(base+file,local)


class Factory(Visit):
    def begin(self):
        self.page.goto(self.base+"#/home")
        self.q("#main[data-route=home]").wait_for()
        if self.width==390:
            self.tap('#header [data-action="theme"]')
            self.q('html.dark').wait_for()
        self.tap('#header [data-action="search"]')
        for term in ('工厂覆盖','类型覆盖','实例覆盖','工厂替换'):
            self.q('#query').fill(term)
            self.q('#matches a[href="#/lesson/uvm-factory"]').first.wait_for()
            hits=self.q('#matches a[href^="#/lesson/"]').evaluate_all('els=>els.map(e=>e.hash)')
            assert hits[0]=='#/'+TARGET,(term,hits)
            assert all('#/lesson/uvm-'+case in hits for case in CASES),hits
            if term=='类型覆盖':self.shot("factory-search","#query")
        self.tap('#matches a[href="#/lesson/uvm-factory"]')
        self.q("#factoryDesk[data-state=ready]").wait_for()
        print(f"PASS {self.width}px search 工厂覆盖 / 类型覆盖 / 实例覆盖 / 工厂替换",flush=True)

    def fit(self):
        bad=self.q('#factoryDesk').evaluate("""e=>{
            const bad=[]
            if(document.documentElement.scrollWidth>innerWidth+1||e.scrollWidth>e.clientWidth+1)bad.push('page')
            for(const x of e.querySelectorAll('summary,fieldset,code,a,button,legend,.fdResults>div')){
                if(!x.clientWidth)continue
                const r=x.getBoundingClientRect()
                if(x.scrollWidth>x.clientWidth+1||r.left< -1||r.right>innerWidth+1||
                   x.matches('button,summary')&&r.height<40)bad.push([x.outerHTML.slice(0,88),r.width,x.scrollWidth,r.height])
            }
            return bad
        }""")
        assert not bad,(self.width,bad[:4])

    def touch(self,target):
        e=self.q(target)
        data=e.evaluate("""x=>{
           x.scrollIntoView({block:'center',behavior:'instant'})
           const r=x.getBoundingClientRect()
           const node=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)
           return [node&&x.contains(node),node?.outerHTML.slice(0,95)]
        }""")
        assert data[0],(target,data)
        self.tap(target)

    def verify_lines(self,refs):
        rows=self.q('#factoryDesk .fdSource').evaluate_all("""groups=>groups.map(g=>[g.querySelector('small').textContent,
          [...g.querySelectorAll('div')].map(row=>[+row.querySelector('i').textContent.slice(1),row.querySelector('code').textContent])])""")
        assert rows
        for path,items in rows:
            assert path in refs,path
            for line,s in items:assert refs[path][line-1].lstrip()==s,(path,line,s)
        self.fit()

    def grade(self,result,refs):
        self.touch('#fdCheck')
        expect(self.q('#fdFeedback')).to_have_attribute('data-result',result)
        self.verify_lines(refs)
        if result=='unknown':
            assert not self.q('#fdFeedback :is(code,.fdResults,.fdSource)').count()
            assert not self.q('#fdNext').count()
            return
        step=int(self.q('#factoryDesk').get_attribute("data-step"))-1
        if step<3:
            expected=EXPECTED[step][int(result=='bad')]
            assert self.q('.fdResults div b:last-child').all_text_contents()==expected
            expect(self.q('#fdFeedback')).to_contain_text("FAC_CREATE")
            expect(self.q('#fdFeedback')).to_contain_text("FAC_CALL")
            self.touch('#fdProof summary')
            expect(self.q('#fdProof')).to_contain_text('FAC_RULE')
            expect(self.q('#fdProof')).to_contain_text('RESULT ctrl='+expected[0])
            self.fit()
            self.touch('#fdProof summary')
            expect(self.q('#fdStage a')).to_have_attribute('href','#/practice/'+CASES[step])
            if result=='bad':assert not self.q('#fdNext').count()

    def inspect(self,refs):
        self.begin()
        before=self.untouched()
        assert not self.q('#fdGuide').evaluate('e=>e.open')
        self.shot('factory-intro','#factoryDesk')
        self.touch('#fdGuide > summary')
        expect(self.q('#factoryDesk')).to_have_attribute("data-step","1")
        self.fit()
        self.grade('bad',refs)
        self.touch('[data-fd-via=factory]')
        self.grade('ok',refs)
        self.shot('factory-via','#fdFeedback')
        self.touch('#fdNext')
        expect(self.q('#fdPath')).to_have_value('env.left')
        self.grade('bad',refs)
        for raw in ('uvm_test_top.env_h.left','env_h.*','left','env_h.left ','<em>试验</em>',''):
            self.q('#fdPath').fill(raw)
            assert not self.q('#fdPreview em').count()
            assert self.q('#fdPreview').text_content()=='uvm_test_top.'+raw
            self.grade('unknown',refs)
            if raw=='uvm_test_top.env_h.left':self.shot('factory-context','#fdPreview')
        self.q('#fdPath').fill('env_h.left')
        self.grade('ok',refs)
        self.shot('factory-path','#fdFeedback')
        self.touch('#fdNext')
        self.grade('bad',refs)
        self.touch('#fdSwap')
        expect(self.q('#fdOrder>div').first).to_contain_text('env_h.left')
        self.grade('ok',refs)
        self.shot('factory-order','#fdFeedback')
        self.touch('#fdNext')
        self.q('#fdAlu').fill('uvm_test_top.env_h.tester_h')
        self.grade('unknown',refs)
        self.q('#fdAlu').fill('uvm_test_top.env.tester_h')
        self.grade('ok',refs)
        self.touch('#fdFeedback summary')
        self.verify_lines(refs)
        expect(self.q('#fdFeedback')).to_contain_text("没有直接打印")
        expect(self.q('#fdFeedback')).to_contain_text("OP_ADD")
        self.shot('factory-alu','#fdTitle')
        expect(self.q('#factoryDesk')).to_have_attribute('data-done','4')
        self.touch('[data-fd-step="2"]')
        expect(self.q('#fdPath')).to_have_value('env_h.left')
        self.q('#fdPath').fill('env.left')
        expect(self.q('#factoryDesk')).to_have_attribute('data-done','3')
        assert not self.q('#fdFeedback .fdResults').count()
        self.q('#fdPath').fill('env_h.left')
        self.q('#fdPath').press('Enter')
        expect(self.q('#factoryDesk')).to_have_attribute('data-done','4')
        assert before==self.untouched()
        self.touch('#fdStage a[href="#/practice/fac-path"]')
        self.q('#factoryLab[data-state=ready]').wait_for()
        self.touch('#facCreate')
        self.touch('#facRaw summary')
        expect(self.q('#facRaw')).to_contain_text('uvm_test_top.env_h.left')
        self.touch('[data-action="predict:0"]')
        expect(self.q('#prediction .feedback.bad')).to_be_visible()
        self.touch('[data-action="predict:2"]')
        expect(self.q('#prediction .feedback.right')).to_be_visible()
        self.page.go_back()
        self.q('#factoryDesk[data-state=ready][data-done="4"][data-step="2"]').wait_for()
        expect(self.q('#fdPath')).to_be_visible()
        expect(self.q('#fdPath')).to_have_value('env_h.left')
        self.touch('#fdReset')
        expect(self.q('#factoryDesk')).to_have_attribute('data-done','0')
        expect(self.q('#factoryDesk')).to_have_attribute('data-step','1')
        self.touch('[data-fd-step="2"]')
        expect(self.q('#fdPath')).to_have_value('env.left')
        self.touch('[data-fd-step="3"]')
        self.page.reload()
        self.q('#factoryDesk[data-state=ready][data-step="1"]').wait_for()
        assert not self.q('#fdGuide').evaluate('e=>e.open')
        print(f"PASS {self.width}px creation, relative path, rule order, ALU inference, direct evidence, predicted practice and progress isolation",flush=True)


def run(base,shots,private):
    with urlopen(base+'api/library',timeout=25) as req:db=json.load(req)
    cases={ex['id']:ex for ex in db['exercises'] if ex['id'] in CASES}
    alu=next(p for p in db['projects'] if p['id']=='uvm-alu')
    keys={'src/fixture.sv':cases[CASES[0]]['fixtureKey'],'logs/alu.log':alu['logKey']}
    for ex in cases.values():
        keys[ex['file']]=ex['key']
        keys[ex['log']]=ex['logKey']
        keys[ex['faultLog']]=ex['faultLogKey']
    keys.update({f['path']:f['key'] for f in alu["files"] if f["path"].rsplit("/",1)[-1] in (
        'add_test.svh','random_test.svh','add_tester.svh','env.svh')})
    assert len(keys)==15
    refs={}
    for name,key in keys.items():
        with urlopen(base+"api/text/"+key,timeout=20) as req:refs[name]=json.load(req)['text'].splitlines()
    invalid=[
        ('fixture','src/fixture.sv','create("env_h", this)','create("env", this)'),
        ('constructor','src/fac-type.sv','left = new','right = new'),
        ('actual-type','logs/fac-type-fault.log','actual=and_tester','actual=xor_tester'),
        ('instance','logs/fac-path.log','rel=env_h.left','rel=env.left'),
        ('rule-order','logs/fac-order-fault.log','rel=env_h.*','rel=env_h.right'),
        ('result','logs/fac-order.log','left=18','left=19'),
        ('alu-name','alu/tb/alu_classes/random_test.svh','create("env", this)','create("env_h", this)'),
        ('alu-run','logs/alu.log','uvm_test_top.env.scoreboard_h','uvm_test_top.env_h.scoreboard_h')]
    errors=[]
    print('In-memory mount' if private else 'Integrated mount',flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in (320,390,1440):
            v=Factory(browser,base,width,shots,errors)
            try:
                preview(v.page,base,private)
                v.inspect(refs)
            finally:
                if errors:print(errors[:4],flush=True)
                v.ctx.close()
        for i,(title,path,old,new) in enumerate(invalid):
            assert old in '\n'.join(refs[path]),title
            v=Factory(browser,base,320,shots,errors,(keys[path],lambda raw:raw.replace(old,new,1)))
            try:
                preview(v.page,base,private)
                v.page.goto(base+'#/'+TARGET)
                v.q('#factoryDesk:is([data-state=error],[data-state=ready])').wait_for(timeout=17000)
                assert v.q('#factoryDesk').get_attribute('data-state')=='error',(title,v.changed)
                assert v.changed
                expect(v.q('#factoryDesk [role=alert]')).to_be_visible()
                assert not v.q('#factoryDesk :is(button,input,details)').count()
                expect(v.q('#quiz')).to_be_visible()
                if not i:v.shot('factory-invalid','#factoryDesk')
                print('PASS rejected',title,flush=True)
            finally:v.ctx.close()
        browser.close()
    assert not errors,errors
    print('PASS factory repair and lookup; no simulation')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    parser.add_argument('--port',type=int)
    parser.add_argument('--preview',type=Path)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots,args.preview)
