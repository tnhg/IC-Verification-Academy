"""Reopen the first planned exercise, take an optional reading detour and keep the original schedule."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').exists())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen


class Student(Session):
    def set_clock(self,day,minute=0):
        self.ctx.clock.set_fixed_time(f'2027-01-{day:02}T21:{minute:02}:00+08:00')

    def check(self,ok,msg):
        if not ok:
            info=f'{self.w}px {self.p.url.split("#")[-1]}: {msg}'
            self.issues.append(info)
            print('FAIL',info,flush=True)

    def reopen(self,minute=9):
        self.p.close()
        self.set_clock(4,minute)
        self.p=self.ctx.new_page()
        self.p.on('pageerror',lambda e:self.errors.append(str(e)))
        self.p.set_default_timeout(6500)
        self.q=self.p.locator
        self.p.goto(self.base)
        self.ready('home')

    def untouched(self):
        state=self.stored()
        assert not state['done'] and not state['wrong'] and not state['ran']
        study=state['study']
        assert not study['credits'] and not study['marks'] and not study['reviews']
        assert not study['memory']

    def start(self,minutes):
        self.link('study')
        for label in [str(minutes)+' 分钟','读源码与实测日志','启用计划']:
            self.tap(self.p.get_by_role('button',name=label,exact=True))
        expect(self.q('.stAgenda')).to_contain_text('待做 '+('12' if minutes==15 else '20')+' 分钟')
        self.home()
        self.begin()
        self.ready('lesson/edge')
        self.q('#studyDock[data-key="l.edge.0"]').wait_for()
        self.wave('0110',2)
        self.set_clock(4,6)
        self.tap('[data-action="edgeFlip:2"]')
        self.wave('0100',3)
        self.untouched()

    def wave(self,d,position):
        e=self.q('#edge')
        expect(e).to_be_visible()
        current=''.join(e.locator('[data-action^="edgeFlip:"]').all_text_contents())
        clock=e.locator('.stepper span').inner_text()
        self.check(current==d and clock==f'第 {position} / 4 拍',
                   f'expected D={d} cursor={position}, got D={current} {clock}')
        self.check(e.locator('[data-action="edgeFlip:'+str(position-1)+'"].sel').count()==1,
                   'selected D cell differs from cursor')
        # Separate the old Q and newly sampled Q rows; do not infer correctness just from a banner.
        rows=e.locator('.linevalues').evaluate_all(
            'rows=>rows.map(row=>[...row.querySelectorAll("button")].map(x=>x.textContent).join(""))')
        self.check(rows==['1234','0'+d[:3],d],f'expected old Q={"0"+d[:3]} and updated Q={d}, got {rows}')
        if d=='0100':
            self.check('已改对' in e.inner_text(),'feedback for the changed third D bit disappeared')

    def focus_work(self,shot='edited'):
        self.q('#edge').evaluate("e=>e.scrollIntoView({block:'center'})")
        self.p.wait_for_function("""()=>JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
            .reader?.points?.edge?.part==='work'""")
        self.shot(shot)

    def return_check(self,ok):
        selector='#quiz .feedback.'+('right' if ok else 'bad')
        feedback=self.q(selector)
        expect(feedback).to_be_visible()
        anchors=feedback.locator('a:visible')
        dest=anchors.first.get_attribute('href') if anchors.count() else None
        self.check(dest=='#/study',f'{"right" if ok else "wrong"} first return goes to {dest} instead of schedule')
        return anchors.first if dest=='#/study' else None

    def finish(self,minutes):
        self.untouched()
        self.set_clock(4,12)
        self.tap(f'#quiz [data-action="answer:{(self.edge+1)%3}"]')
        self.return_check(False)
        assert self.stored()['wrong']['edge']
        self.tap(f'#quiz [data-action="answer:{self.edge}"]')
        ret=self.return_check(True)
        self.q('#quiz .feedback').evaluate("e=>e.scrollIntoView({block:'center'})")
        self.shot('answer')
        if ret:
            self.tap(ret)
            self.ready('study')
        else:
            self.home()
            self.link('study')
        study=self.stored()['study']
        assert study['credits']=={'l.edge.0':'2027-01-04'} and not study['reviews'] and not study['marks']
        assert self.stored()['done']=={'edge':True} and not self.stored()['wrong']
        expect(self.q('.stAgenda')).to_contain_text('已做约 12 分钟')
        expect(self.q('.stAgenda')).to_contain_text(f'待做 {0 if minutes==15 else 8} 分钟')
        self.reopen(16)
        self.hero('study' if minutes==15 else 'first')
        self.shot('after')

    def resume(self,minutes,primary):
        self.start(minutes)
        # Save a non-default cursor, distinct from the cell that was changed.
        pos=4 if primary else 3
        if pos==4:
            self.tap('#edge [data-action=edgeNext]')
        self.wave('0100',pos)
        self.focus_work()
        self.reopen()
        self.shot('home')
        self.untouched()
        saved=self.q('.rdResume:visible')
        self.check(saved.count()==1,'missing reading bookmark on home page')
        if primary or not saved.count():
            self.begin()
        else:
            self.tap('.rdResume')
        self.ready('lesson/edge')
        self.q('#studyDock[data-key="l.edge.0"]').wait_for()
        self.check('/study-l.edge.0' in self.p.url,'reading resume lost the active study key')
        self.p.evaluate('()=>new Promise(res=>requestAnimationFrame(()=>requestAnimationFrame(res)))')
        self.check(self.q('#edge').evaluate('e=>e.getBoundingClientRect().top<innerHeight&&e.getBoundingClientRect().bottom>60'),
                   'resume opened the chapter title instead of the exercise')
        self.shot('landing')
        self.wave('0100',pos)
        self.finish(minutes)

    def peek(self):
        self.start(30)
        self.tap('#main [data-meaning="4"]')
        expect(self.q('#rdDefinition')).to_contain_text('沿前 Q')
        self.tap('#rdSaveWord')
        self.tap('#rdDefinition .rdMore')
        self.ready('lesson/sv-enable-delay')
        self.shot('aside')
        self.untouched()
        expect(self.q('.rdReturn')).to_contain_text('回到原课')
        self.check(not self.q('#studyDock [data-study^="mark:"]:visible').count(),'a supplemental reading offered an unrelated check-in')
        self.check(not self.q('#studyDock:visible').count() or '主题 02' not in self.q('#studyDock').inner_text(),
                   'new topic replaced current task in the supplemental lesson')
        self.tap('.rdReturn')
        self.ready('lesson/edge')
        self.q('#studyDock[data-key="l.edge.0"]').wait_for()
        self.check('/study-l.edge.0' in self.p.url,'supplement return lost the active study key')
        self.check(self.q('.snippet').first.evaluate('e=>e.getBoundingClientRect().top<innerHeight&&e.getBoundingClientRect().bottom>50'),
                   'supplement did not return to the source code paragraph')
        self.wave('0100',3)
        assert 'Sampling' in self.stored()['notes']['edge']
        self.finish(30)

    def nested(self):
        self.start(30)
        # Repeatedly leave the source lesson. The second peek is a second hop, not a new assignment.
        for i in range(2):
            self.tap('[data-meaning="2"]')
            expect(self.q('#rdDefinition')).to_contain_text('D / Q')
            self.tap('#rdDefinition .rdMore')
            self.ready('lesson/nba')
            self.check(not self.q('#studyDock:visible').count(),'new assignment on the first optional hop')
            self.tap('[data-meaning="3"]')
            expect(self.q('#rdDefinition')).to_contain_text('b <= a')
            self.tap('#rdDefinition .rdMore')
            self.ready('lesson/sv-enable-delay')
            self.check(not self.q('#studyDock:visible').count(),'new assignment on the second optional hop')
            expect(self.q('.rdReturn')).to_contain_text('读懂第一张时序图')
            self.untouched()
            if i==0:
                self.p.reload()
                self.ready('lesson/sv-enable-delay')
                self.shot('nested-aside')
                self.tap('.rdReturn')
            else:
                self.reopen(10)
                self.shot('nested-home')
                self.begin()
            self.ready('lesson/edge')
            self.q('#studyDock[data-key="l.edge.0"]').wait_for()
            self.check('/study-l.edge.0/at/1' in self.p.url,'did not resume the original second paragraph')
            target=self.q('p[data-section="1"]').first
            self.check(target.evaluate('e=>e.getBoundingClientRect().top<innerHeight&&e.getBoundingClientRect().bottom>50'),
                       'original D / Q paragraph not visible on return')
            self.wave('0100',3)
        self.shot('nested-back')
        self.finish(30)

    def plain(self):
        # A learner without a plan must still have the ordinary next-step suggestion.
        self.begin()
        self.ready('lesson/edge')
        self.wave('0110',2)
        self.tap('[data-action="edgeFlip:0"]')
        self.tap('[data-action="edgeFlip:3"]')
        self.wave('1111',4)
        self.focus_work('plain-edited')
        self.reopen(4)
        self.tap('.rdResume')
        self.ready('lesson/edge')
        self.check(self.p.url.endswith('#/lesson/edge/at/work'),'plain lesson should not activate a plan')
        self.wave('1111',4)
        self.tap('#edge [data-action=edgeReset]')
        self.wave('0110',2)
        self.p.reload()
        self.ready('lesson/edge')
        self.wave('0110',2)
        assert not self.q('#studyDock').count()
        self.untouched()
        self.tap(f'#quiz [data-action="answer:{self.edge}"]')
        expect(self.q('#quiz .feedback.right a').first).to_have_attribute('href','#/first')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    args.preview=None
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    issues=[]
    with service as base,sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        db=json.load(urlopen(base+'api/library',timeout=30))
        for width,label,task in [(320,'primary 30 min',lambda s:s.resume(30,True)),
                                 (390,'reading bookmark 15 min',lambda s:s.resume(15,False)),
                                 (1440,'supplement and term note',lambda s:s.peek()),
                                 (320,'nested supplements, refresh and closed tab',lambda s:s.nested()),
                                 (390,'plain lesson and reset',lambda s:s.plain())]:
            s=Student(browser,base,db,width,args)
            s.issues=[]
            task(s)
            assert not s.errors,s.errors
            print('FAIL' if s.issues else 'PASS',width,label,flush=True)
            issues.extend(s.issues)
            s.ctx.close()
        browser.close()
    assert not issues,f'{len(issues)} continuation issues, see FAIL rows'


if __name__=='__main__':
    main()
