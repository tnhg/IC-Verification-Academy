"""Check the three object identity exercises using fresh browser data and read-only records."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen

ROOT=next(d for d in Path(__file__).resolve().parents if (d/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from bridge_ui import Visit, site, sync_playwright, expect

LESSONS={'objects':1,'uvm-clone':2,'uvm-object-copy':2,'uvm-object-create':2,'uvm-field-compare':3,'job-field-review':3}


def overlay(page,base,folder):
    if not folder:
        return
    app=(ROOT/'web/app.js').read_text(encoding='utf-8')
    html=(ROOT/'web/index.html').read_text(encoding='utf-8')
    if 'objectMap.js' not in app:
        anchor=" (x.id==='uvm-factory'?factoryDesk(db,{text,esc,ic,link}):'')+"
        assert app.count(anchor)==1
        app="import {objectMap} from './objectMap.js'\n"+app.replace(anchor,
            " ("+json.dumps(list(LESSONS))+".includes(x.id)?objectMap(db,{text,esc,ic,link},x.id):'')+\n"+anchor)
    if 'objectMap.css' not in html:
        html=html.replace('</head>','<link rel="stylesheet" href="/objectMap.css"></head>')
    assets={'':('text/html',html),'app.js':('application/javascript',app)}
    for ext,mime in [('js','application/javascript'),('css','text/css')]:
        name='objectMap.'+ext
        assets[name]=(mime,(folder/name).read_text(encoding='utf-8'))
    def send(route):
        assert route.request.method=='GET'
        mime,data=assets[route.request.url[len(base):]]
        route.fulfill(content_type=mime+'; charset=utf-8',body=data)
    for name in assets:
        page.route(base+name,send)


class ObjectVisit(Visit):
    def fit(self):
        bad=self.q('#objectMap').evaluate("""e=>{
          const bad=[]
          if(document.documentElement.scrollWidth>innerWidth+1||e.scrollWidth>e.clientWidth+1)bad.push('page')
          for(const el of e.querySelectorAll('summary,button,pre,.omRef,.omNode,legend,a')){
            const r=el.getBoundingClientRect()
            if(!r.width||!el.clientWidth)continue
            if(r.left< -1||r.right>innerWidth+1||el.scrollWidth>el.clientWidth+1||el.matches('button,summary')&&r.height<40)
              bad.push([el.outerHTML.slice(0,70),el.clientWidth,el.scrollWidth,Math.round(r.height)])
          }
          return bad
        }""")
        assert not bad,(self.width,bad)

    def open_map(self,lesson):
        self.page.goto(self.base+'#/lesson/'+lesson)
        self.q('#objectMap[data-state=idle]').wait_for()
        assert not self.q('#objectMap').evaluate('e=>e.open')
        assert not self.q('#omBody button').count()
        self.tap('#objectMap > summary')
        if self.damage:
            self.q('#objectMap[data-state=error]').wait_for()
            assert self.changed and not self.q('#omBody button').count()
            expect(self.q('#objectMap [role=alert]')).to_be_visible()
        else:
            self.q(f'#objectMap[data-state=ready][data-step="{LESSONS[lesson]}"]').wait_for()
            self.fit()

    def cells(self,values):
        assert self.q('#omGraph .omNode b').all_text_contents()==values
        rects=self.q('#omGraph').evaluate("""e=>['.omRef','.omNode'].map(sel=>[...e.querySelectorAll(sel)].map(el=>{
           const r=el.getBoundingClientRect();return [r.x,r.right,r.y,r.bottom]
        }))""")
        names,cells=rects
        assert len(names)==2 and names[0][3]<=names[1][2]+1,rects
        for i,row in enumerate(names):
            target=cells[0 if len(cells)==1 else i]
            assert row[1]<=target[0] and target[2]<=(row[2]+row[3])/2<=target[3],rects
        self.fit()

    def exercise(self,correct,before,after,source,result,tag):
        self.cells(before)
        self.tap(f'#omAsk [data-om-answer="{1-correct}"]')
        expect(self.q('#omFeedback')).to_contain_text('再沿箭头')
        self.tap(f'#omAsk [data-om-answer="{correct}"]')
        expect(self.q('#omFeedback')).to_contain_text('判断正确')
        self.cells(after)
        self.shot(tag,'#omGraph')
        self.tap('#omMore [data-om-time="0"]')
        self.cells(before)
        self.tap('#omMore [data-om-time="1"]')
        self.cells(after)
        self.tap('#omEvidence summary')
        raw=(ROOT/source).read_text(encoding='utf-8').splitlines()
        log=self.q('#omEvidence pre').first.text_content()
        for n in result:
            assert 'L'+str(n)+'  '+raw[n-1].strip() in log,(source,n,log)
        self.fit()
        self.tap('#omEvidence summary')

    def visit(self):
        self.open_map('objects')
        if self.width==390:
            self.tap('#header [data-action=theme]')
            self.q('html.dark').wait_for()
        self.exercise(0,['6','6'],['9','6'],'labs/exercises/logs/handle-copy.log',[38],'handles')
        self.tap('#omNext')
        self.exercise(0,['11','11'],['22','11'],'labs/objects/logs/object-snapshot.log',[64,65,68,70],'deep')
        self.tap('#omModes [data-om-mode="1"]')
        expect(self.q('#omFeedback')).to_have_text('')
        self.exercise(1,['11'],['22'],'labs/objects/logs/object-snapshot-fault.log',[64,65,66,68],'shared')
        self.tap('#omFactory summary')
        expect(self.q('#omFactory')).to_contain_text('factory=replacement clone=frame name=monitor same_outer=0 same_child=1')
        self.shot('factory','#omFactory p:nth-of-type(2)')
        self.fit()
        self.tap('#omNext')
        self.exercise(1,['2','2'],['2','5'],'labs/fieldlab/logs/fld-compare.log',[66,79,82,83],'checked')
        self.tap('#omModes [data-om-mode="1"]')
        self.exercise(0,['2','2'],['2','5'],'labs/fieldlab/logs/fld-compare-fault.log',[67,80,83,84],'skipped')
        self.tap('#omTabs [data-om-tab="0"]')
        self.cells(['6','6'])
        state=json.loads(self.page.evaluate('localStorage.getItem("ic-academy.v1")') or '{}')
        assert all(not state.get(k) for k in ('done','ran','predict','checks','works','wrong'))
        self.tap('#omRoutes a[href="#/practice/handle-copy"]')
        self.q('#main[data-route="practice/handle-copy"]').wait_for()
        for lesson in list(LESSONS)[1:]:
            self.open_map(lesson)
            if lesson=='uvm-object-create':
                self.tap('#omFactory summary')
                self.tap('#omFactory a[href="#/practice/fac-type"]')
                self.q('#main[data-route="practice/fac-type"]').wait_for()
            if lesson=='uvm-object-copy':
                self.tap('#omRoutes a[href="#/practice/object-snapshot"]')
                self.q('#main[data-route="practice/object-snapshot"]').wait_for()
            if lesson=='uvm-field-compare':
                self.tap('#omRoutes a[href="#/practice/fld-compare"]')
                self.q('#main[data-route="practice/fld-compare"]').wait_for()
        print(f'PASS {self.width} | 6 lessons | 5 predictions | 4 real practice links | no credit',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview',type=Path)
    parser.add_argument('--port',type=int)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    errors=[]
    with site(args.port) as base, sync_playwright() as pw:
        cases={x['id']:x for x in json.load(urlopen(base+'api/library'))['exercises']}
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            trial=ObjectVisit(browser,base,width,args.shots,errors)
            try:
                overlay(trial.page,base,args.preview)
                trial.visit()
            except Exception:
                if args.shots:
                    args.shots.mkdir(parents=True,exist_ok=True)
                    trial.page.screenshot(path=args.shots/f'{width}-failed.png')
                raise
            finally:
                trial.ctx.close()
        faults=[(eid,k) for eid in ('handle-copy','object-snapshot','fld-compare')
                for k in ('key','logKey','faultLogKey','fixtureKey') if cases[eid].get(k)]
        for eid,key in faults:
            trial=ObjectVisit(browser,base,320,args.shots,errors,(cases[eid][key],lambda s:s[:-15]))
            try:
                overlay(trial.page,base,args.preview)
                trial.open_map('objects')
            finally:
                trial.ctx.close()
        assert not errors,errors
        print(f'PASS {len(faults)} broken sources/logs rejected | GET-only')
        browser.close()


if __name__=='__main__':
    main()
