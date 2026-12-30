"""Two different misses on one lesson. Fresh Chrome profiles, GET-only, no simulator."""
import argparse
import json
import sys
from pathlib import Path

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.path.insert(0, str(ROOT/'tests'))
sys.dont_write_bytecode=True
from journey_ui import Session, site, sync_playwright, urlopen, expect


class Pair(Session):
    def get(self, route):
        req=route.request
        if req.method!='GET' or not req.url.startswith(self.base):
            self.errors.append(req.method+' '+req.url)
            return route.abort()
        name=req.url[len(self.base):]
        if self.args.preview and name in ('study.js','syllabus.js'):
            return route.fulfill(path=self.args.preview/name,content_type='application/javascript')
        return route.continue_()

    def menu(self, path):
        if self.mobile:
            self.tap('#header [data-action=menu]')
        self.tap(f'#side a[href="#/{path}"]')
        self.ready(path)

    def memory(self):
        st=self.stored()
        assert st['study']['reviews']=={'2027-01-05':1}
        assert st['done']['edge'] and not st['ran']
        return st['study']['memory']['edge']

    def snap(self,name,selector):
        self.q(selector).first.evaluate("e=>e.scrollIntoView({block:'center'})")
        self.ready('study/review')
        self.shot(name)

    def day1(self):
        self.plan()
        self.tap('#main a[href^="#/lesson/edge/study-"]')
        self.edge_done()
        self.tap('#quiz .feedback.right .quizReturn')
        self.ready('study')
        # Keep another question due on day two. The remaining correction must take priority.
        self.link('first')
        for k,v in [('ns',100),('ew',100),('next',None),('obs',7),('next',None),('toggle',1),('toggle',2),('next',None)]:
            self.tap(f'[data-fc="{k}"]'+(f'[data-value="{v}"]' if v is not None else ''))
        self.q('[data-fc=export]').wait_for()
        self.link('project/traffic/quiz')
        self.tap('[data-action=log]')
        self.q('dialog[open] .log').wait_for()
        self.tap('dialog[open] [data-action=close]')
        answer=next(x['quiz']['answer'] for x in self.db['projects'] if x['id']=='traffic')
        self.tap(f'#quiz [data-action="answer:{answer}"]')
        self.q('#quiz .feedback.right').wait_for()
        assert not self.errors,self.errors

    def day2(self):
        self.open_day(5)
        self.hero('study/review/edge')
        self.menu('study')
        assert self.q('.stReviewLine').count()==2
        self.link('study/review/edge')
        self.is_variant(True)
        self.tap('[data-study="answer:edge:0"]')
        self.q('.stFeedback[data-correct=false]').wait_for()
        assert self.memory()['pending']

    def miss_original(self):
        self.menu('review')
        expect(self.q('.stHint')).to_contain_text('换场景待订正 1 题')
        self.link('study/review')
        self.link('lesson/edge/recall')
        self.tap('#quiz [data-action="answer:0"]')
        self.q('#quiz .feedback.bad').wait_for()

    def is_variant(self,expected):
        quiz=(self.db['revisit']['edge'] if expected else
              next(x['quiz'] for c in self.db['chapters'] for x in c['lessons'] if x['id']=='edge'))
        expect(self.q('[data-recall=edge] h2')).to_have_text(quiz['q'])

    def both(self):
        self.menu('review')
        expect(self.q('.stHint')).to_contain_text('换场景待订正 1 题')
        expect(self.q('.tabs a[href="#/review/wrong"]')).to_contain_text('原题待订正 1')
        self.link('study/review')
        self.q('[data-study="switch:edge:0"]').wait_for()
        for j in (1,0,1):
            self.tap(f'[data-study="switch:edge:{j}"]')
            self.is_variant(bool(j))
            assert self.q(f'[data-study="switch:edge:{j}"]').get_attribute('aria-pressed')=='true'
        assert self.memory()['attempts']==3
        assert self.q('#stHistory details').count()==2
        assert self.q('.stLine [data-study="pick:edge"]').count()==1
        self.snap('pair-switch','.stPrompt')

    def correct(self,variant):
        self.is_variant(variant)
        right=self.db['revisit']['edge']['answer'] if variant else self.edge
        self.tap(f'[data-study="answer:edge:{right}"]')
        self.q('.stFeedback[data-correct=true]').wait_for()

    def check_remaining(self,variant,from_card=True):
        m=self.memory()
        assert m['pending'] and m['stage']==0 and m['variant']==variant,m
        assert bool(self.stored()['wrong'].get('edge'))!=variant
        if from_card:
            expect(self.q('.stFeedback h2')).to_contain_text('还需订正')
            self.snap('pair-partial','.stFeedback')
            self.tap('[data-study=next]')
        self.is_variant(variant)
        assert not self.q('[data-study^="switch:edge:"]').count()
        for v,k in [(True,'variant'),(False,'base')]:
            title=self.q(f'[data-miss="edge-{k}"] summary').inner_text()
            assert ('待订正' in title)==(variant==v),title
        self.menu('review')
        expect(self.q('.stHint')).to_contain_text(f'换场景待订正 {int(variant)} 题')
        expect(self.q('.tabs a[href="#/review/wrong"]')).to_contain_text(f'原题待订正 {int(not variant)}')
        self.link('study/review')
        self.correct(variant)
        expect(self.q('.stFeedback h2')).to_contain_text('下次复习 2027-01-06')
        m=self.memory()
        assert (m['stage'],m['pending'],m['errors'],m['attempts'])==(1,False,2,5),m
        assert not self.stored()['wrong']
        for key,s in [('base','和 D 一起改变'),('variant','1、0、1')]:
            sel=f'#stHistory [data-miss="edge-{key}"]'
            self.tap(sel+' summary')
            expect(self.q(sel+' p').nth(1)).to_contain_text(s)
            expect(self.q(sel+' summary')).to_contain_text('2027-01-05')
        self.snap('pair-history','#stHistory')
        self.menu('study')
        expect(self.q('.stAgenda .pass')).to_contain_text('已做约 3 分钟')
        assert not self.q('.stAgenda a[href="#/study/review/edge"]').count()
        assert self.q('.stAgenda a[href="#/study/review/traffic"]').count()==1
        self.open_day(6)
        self.menu('study')
        self.link('study/review/edge')
        self.is_variant(True)
        self.correct(True)
        st=self.stored()['study']
        assert st['reviews']=={'2027-01-05':1,'2027-01-06':1}
        assert st['memory']['edge']['due']=='2027-01-09'
        assert not self.errors,self.errors

    def backup(self):
        self.q('[data-action=storage]').evaluate('e=>e.click()')
        with self.p.expect_download() as dl:
            self.tap('[data-action=export]')
        return dl.value.path().read_bytes()

    def restore(self,raw):
        self.open_day(5)
        self.q('[data-action=storage]').evaluate('e=>e.click()')
        self.q('#restore').set_input_files(dict(name='pair.json',mimeType='application/json',buffer=raw))
        self.q('dialog[open]').wait_for(state='hidden')
        self.p.reload()
        self.ready('home')
        assert self.memory()['pending']


def run(browser,base,db,width,args):
    s=Pair(browser,base,db,width,args)
    s.day1()
    s.day2()
    if width==320:
        # Restore exactly the v1 summary fields; old files have no per-question slots.
        old=json.loads(s.backup().decode('utf-8-sig'))
        del old['data']['study']['memory']['edge']['misses']
        assert not s.errors
        s.ctx.close()
        s=Pair(browser,base,db,width,args)
        s.restore(json.dumps(old).encode())
        print('PASS 320 | transfer miss imported from v1 summary without per-question fields')
    s.miss_original()
    if width==320:
        # Original reproduction: correcting the original in the lesson must keep the transfer due.
        s.tap(f'#quiz [data-action="answer:{s.edge}"]')
        s.tap('#quiz .quizReturn')
        s.ready('study/review/edge')
        s.check_remaining(True,False)
        print('PASS 320 touch | original corrected in lesson, transfer still due')
    else:
        s.both()
        if width==1440:
            raw=s.backup()
            assert not s.errors
            s.ctx.close()
            s=Pair(browser,base,db,width,args)
            s.restore(raw)
            s.both()
            print('PASS 1440 | export and restore both pending in a fresh profile')
        first=width==390
        s.tap(f'[data-study="switch:edge:{int(first)}"]')
        s.correct(first)
        s.check_remaining(not first)
        print('PASS',width,'|','transfer first' if first else 'original first','| both histories, 3 minutes, next interval')
    s.ctx.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--preview',type=Path)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    with site() as base,sync_playwright() as pw:
        db=json.load(urlopen(base+'api/library'))
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            run(browser,base,db,width,args)
        browser.close()
