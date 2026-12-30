"""A first-week reader corrects a SPI mistake, finds the fault and returns to the same file.

Run python -B tests/project_return_ui.py [--port N] [--shots DIR].
Fresh independent Chrome profiles on a temporary GET-only service. No simulation.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen

PROJECT='project/spi-master'
DEBUG='debug/spi-master'
TASK='core/1/3'
BENCH='spi/Verilog/sim/SPI_Master_TB.sv'
CHECKER='spi/mode_sweep.sv'
NOTE='我手算把 0xC1 最高位改成 0 会得到 0x41。尚未运行。'


class Pupil(Session):
    def go(self,name):
        if self.mobile:
            self.tap('#header [data-action=menu]')
        self.tap(f'#side a[href="#/{name}"]')
        self.ready(name)

    def open(self,path):
        # File information may be encoded in the final route segment.
        self.tap(f'#main a[href^="#/{path}"]:visible')
        self.ready(path)

    def ensure(self,ok,label):
        if not ok:
            self.failures.append(f'{self.w} {self.p.url.split("#")[-1]} {label}')
            print('FAIL',self.failures[-1],flush=True)
        return bool(ok)

    def snap(self,tag,selector):
        self.q(selector).first.evaluate("e=>e.scrollIntoView({block:'center'})")
        self.shot(tag)

    def load_source(self):
        self.q('#sourceCode .codebody > div').first.wait_for()
        return self.q('#selectFile option:checked').text_content()

    def select_file(self,path):
        self.q('#selectFile').select_option(label=path)
        expect(self.q('#sourceCode .codebar b')).to_contain_text(path.split('/')[-1])
        if path==CHECKER:
            expect(self.q('#sourceCode')).to_contain_text('tx[7-samples]')

    def check_source(self,path):
        selected=self.load_source()
        self.ensure(selected==path,f'expected {path}, displayed {selected}')
        if selected==CHECKER:
            expect(self.q('#sourceCode .codebar b')).to_contain_text('mode_sweep.sv')
            expect(self.q('#fileNote')).to_contain_text('MOSI')
            code=self.q('#sourceCode .codebody > div').nth(23)
            expect(code).to_contain_text('tx[7-samples]')
        if selected==BENCH:
            expect(self.q('#sourceCode .codebody > div').nth(74)).to_contain_text("SendSingleByte(8'hC1)")
        self.layout()

    def layout(self):
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        assert not self.errors,self.errors
        assert not self.stored()['ran']

    def task_project(self):
        self.link('core')
        self.link('core/1/1')
        self.link(TASK)
        self.tap('[data-core="pin:75"]')
        expect(self.q('#coPins')).to_contain_text('L75')
        self.open(PROJECT)
        self.check_source(BENCH)
        self.q('#note').fill(NOTE)
        self.select_file(CHECKER)
        self.check_source(CHECKER)
        self.snap(self.scenario+'-chosen','#selectFile')

    def return_from_fault(self,path,expected):
        self.open(DEBUG)
        self.tap('[data-action="evidence:1"]')
        expect(self.q('#finding .bad')).to_be_visible()
        self.tap('[data-action="evidence:2"]')
        expect(self.q('#finding .right')).to_contain_text('采样序号')
        expect(self.q('#ticketLab')).to_have_attribute('data-state','ready')
        self.snap('evidence','#finding .feedback')
        self.tap(f'#finding a[href^="#/{PROJECT}"]')
        self.ready(PROJECT)
        self.check_source(path)
        if expected:
            self.ensure(self.q(f'#main a[href="#/{expected}"]:visible').count(),
                        'missing original task after entering the project again')
            expect(self.q('#note')).to_have_value(NOTE)
        else:
            assert not self.q('#coBack,#weekBack').count()
        self.snap('returned','#selectFile')

    def finish_work(self):
        ret=self.q(f'#main a[href="#/{TASK}"]:visible').first
        if self.ensure(ret.count(),'missing project return link after correction'):
            self.tap(ret)
            self.ready(TASK)
            expect(self.q('#coPins')).to_contain_text('L75')
            expect(self.q('[data-core="pin:75"]')).to_have_attribute('aria-pressed','true')
            self.snap('work','#coToday')
            self.layout()

    def debug_roundtrip(self):
        self.task_project()
        self.return_from_fault(CHECKER,TASK)
        self.finish_work()

    def correction(self):
        self.task_project()
        self.tap('[data-action="answer:0"]')
        expect(self.q('#quiz .feedback.bad')).to_be_visible()
        assert 'spi-master' in self.stored()['wrong']
        self.open_day(5)
        self.go('review')
        self.open(PROJECT)
        self.check_source(CHECKER)
        expect(self.q('#note')).to_have_value(NOTE)
        self.tap('[data-action="answer:1"]')
        expect(self.q('#quiz .feedback.right')).to_be_visible()
        assert 'spi-master' not in self.stored()['wrong']
        self.ensure(self.q(f'#quiz .feedback a[href="#/{TASK}"]:visible').count(),
                    'quiz correction lacks the original task as a next step')
        self.snap('correction','#quiz .feedback.right')
        if self.load_source()==CHECKER:
            self.return_from_fault(CHECKER,TASK)
            self.finish_work()
        self.layout()

    def filename_search(self):
        self.task_project()
        self.select_file(BENCH)
        self.tap('#header [data-action=search]')
        self.q('#query').fill('mode_sweep.sv')
        self.snap('search','#matches a')
        self.tap('#matches a')
        self.ready(PROJECT)
        self.check_source(CHECKER)
        expect(self.q('#note')).to_have_value(NOTE)
        self.snap('search-result','#selectFile')
        self.finish_work()

    def plain(self):
        self.p.goto(self.base+'#/'+PROJECT)
        self.ready(PROJECT)
        self.select_file(CHECKER)
        self.return_from_fault(CHECKER,None)
        self.tap('[data-action="answer:0"]')
        self.go('review')
        self.open(PROJECT)
        assert not self.q('#coBack,#weekBack').count()
        self.tap('[data-action="answer:1"]')
        assert not self.q('#quiz .feedback a[href^="#/core/"]').count()
        self.layout()

    def invalid(self):
        for tail in ('core-1-3/file-9999','core-1-3/file--2','core-1-3/file-no'):
            self.p.goto(self.base+'#/'+PROJECT+'/'+tail)
            self.ready(PROJECT)
            self.check_source(BENCH)
        for tail in ('core-10-1','core-1-1'):
            self.p.goto(self.base+'#/'+PROJECT+'/'+tail)
            self.ready(PROJECT)
            assert not self.q('#coBack').count()
            self.layout()


def main():
    actions=('debug_roundtrip','correction','filename_search','plain','invalid')
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int)
    ap.add_argument('--shots',type=Path)
    ap.add_argument('--only',choices=actions)
    args=ap.parse_args()
    args.preview=None
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    failures=[]
    with service as base,sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        db=json.load(urlopen(base+'api/library',timeout=25))
        for width,name in [(320,'debug_roundtrip'),(390,'correction'),
                           (320,'filename_search'),(1440,'filename_search'),
                           (1440,'plain'),(390,'invalid')]:
            if args.only and name!=args.only:
                continue
            p=Pupil(browser,base,db,width,args)
            p.scenario=name
            p.failures=[]
            try:
                getattr(p,name)()
                failures+=p.failures
                assert not p.errors,p.errors
                print('FAIL' if p.failures else 'PASS',width,name,flush=True)
            finally:
                p.ctx.close()
        browser.close()
    assert not failures,f'{len(failures)} failed checks'


if __name__=='__main__':
    main()
