"""Verify fire's local 8-vector preview against the generated classroom inputs.

python -B tests/fire_preview_ui.py [--shots DIR] [--width 320|390|1440]
Works in fresh Chrome profiles. No saved answers or simulator results are injected.
All HTTP requests except local GETs are blocked by the context and the temporary service.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen
from labs.workshop import engine

ROUTE='workshop/fire'
STARTER='valid && ready'
FIX='rst_n && valid && ready'
INVERT='!rst_n && valid && ready'
OR='rst_n || valid && ready'
WANT='00000001'
NEST='('*12+FIX+')'*12
LIMIT='!1'+'||0'*47
TOO_DEEP='('*13+FIX+')'*13
TOO_LONG='0'+'||0'*48
NONSPACE=('rst_n\u00a0&& valid && ready','valid\u3000&& ready','\f1')
WORK='core/1/5'
NOTE='原版发送 C1，回环收到 C1。表达式推演与此分开。'
# Left to right, input tuple (rst_n, valid, ready) runs from 000 to 111.
# Literal expectations deliberately do not implement or invoke the browser's parser.
TABLES={
    STARTER:'00010001',
    INVERT:'00010000',
    OR:'00011111',
    '(rst_n || valid) && ready':'00010101',
    'rst_n && (valid || ready)':'00000111',
    'rst_n && valid && ready':WANT,
    '!(!rst_n || !valid || !ready)':WANT,
    '0':'00000000',
    '1':'11111111',
    'rst_n':'00001111',
    'valid':'00110011',
    'ready':'01010101',
    '!valid || ready && rst_n':'11001101',
    '(0 || valid) && (ready && 1)':'00010001',
    '  rst_n&&\n(valid\t&&ready) ':WANT,
    "1'b1 && !1'B0 && (rst_n && valid && ready)":WANT,
    NEST:WANT,
    LIMIT:'00000000',
}
INVALID=(
    '!!valid', '! !ready', '', ' \t', 'rst_n &&', '(valid || ready', 'valid)', 'valid ready', 'rst_n && VALID',
    'valid = ready', 'valid & ready', 'valid == ready', 'rst_n && 2', 'ready;',
    '()', '!', '|| valid', 'ready && || rst_n', 'rst_n && 0 1',
)


def confirm_spec(db):
    case=next(item for item in db['workshop'] if item['id']=='fire')
    assert case['total']==8 and case['positives']==1
    assert list(case['signals'])==['rst_n','valid','ready']
    assert case['starter']==STARTER and case['solution']==FIX
    # solve builds SV text only. It never invokes judge(), run_local() or an external process.
    for expr in (STARTER,INVERT,OR,FIX,NEST,LIMIT):
        _,source=engine.solve(dict(id='fire',expr=expr))
        pattern=r"rst_n=1'b([01]); valid=1'b([01]); ready=1'b([01]); check_one\(1'b([01])\);"
        rows=re.findall(pattern,source)
        assert [''.join(a[:3]) for a in rows]==[format(i,'03b') for i in range(8)]
        assert ''.join(a[3] for a in rows)==WANT
        assert source.index('total = total + 1;')<source.index('MISS %0d')
    for expr in (TOO_DEEP,TOO_LONG,*NONSPACE):
        try:
            engine.solve(dict(id='fire',expr=expr))
        except ValueError:
            pass
        else:
            raise AssertionError('unexpectedly in SV classroom grammar: '+repr(expr))
    assert [i for i,(got,want) in enumerate(zip(TABLES[STARTER],WANT),1) if got!=want]==[4]
    assert [i for i,(got,want) in enumerate(zip(TABLES[INVERT],WANT),1) if got!=want]==[4,8]
    assert [i for i,(got,want) in enumerate(zip(TABLES[OR],WANT),1) if got!=want]==[4,5,6,7]
    print('PASS generated SV truth inputs 000..111, starter only row 4 differs, reference only row 8 positive',flush=True)


class Student(Session):
    def safety(self):
        assert not self.errors,self.errors
        stored=self.p.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')")
        for key in ('predict','wrong','judged','ran','done'):
            assert not stored.get(key,{}).get('fire'),(key,stored[key])
        assert not self.q('#judgeResult .judgeReceipt,#counterExample').count()
        expect(self.q('#judgeCount')).to_contain_text('0 /')
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(self.w,self.p.url)

    def start(self):
        if self.w==390:
            self.tap('#header [data-action=theme]')
            expect(self.q('html')).to_have_class(re.compile(r'\bdark\b'))
        self.tap('#header [data-action=search]')
        for term in ('写检查器','写检查条件','写表达式','改代码'):
            self.q('#query').fill(term)
            expect(self.q('#matches a').first).to_have_attribute('href','#/'+ROUTE)
            if term=='写检查器':self.shot('search')
        self.tap('#matches a')
        self.ready(ROUTE)
        assert not self.q('#coBack').count()
        self.home()
        self.link('core')
        self.link('core/1/1')
        assert not self.q('#coWorkshop').count()
        self.link(WORK)
        self.q('#coDraft').fill(NOTE)
        self.tap('[data-core="pin:33"]')
        expect(self.q('#coPins')).to_contain_text('L33')
        expect(self.q('#coWorkshop')).to_contain_text('选学')
        expect(self.q('#toast')).to_have_css('opacity','0')
        self.snap('portfolio','#coWorkshop')
        self.tap('#coWorkshop a')
        self.ready(ROUTE)
        self.href('#coBack a',WORK)
        self.expr=self.q('#expr')
        self.table=self.q('#fireTable')
        self.rows=self.q('#fireTable [data-vector]')
        self.explain=self.q('#fireExplain')
        expect(self.q('#firePreview')).to_be_visible()
        expect(self.expr).to_have_value(STARTER)
        expect(self.q('#fireGuide')).to_contain_text('推演 8 组输入')
        expect(self.q('#fireGuide')).to_contain_text('编译并验证')
        self.snap('entry','#fireGuide')
        self.tap('.fireOps summary')
        assert all(symbol in self.q('.fireOps').inner_text() for symbol in ('!','&&','||'))
        self.snap('operators','.fireOps')
        self.tap('.fireOps summary')
        expect(self.expr).to_have_value(STARTER)
        assert not self.rows.count()
        self.safety()

    def snap(self,tag,selector):
        self.q(selector).first.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        self.shot(tag)

    def stale(self):
        expect(self.table).to_have_attribute('data-state','stale')
        expect(self.table).to_contain_text('重新')
        expect(self.explain).to_have_count(0)
        assert not self.q('#fireTable [data-vector]:visible:not(:disabled)').count()
        self.safety()

    def preview(self,expr,example=False):
        if not example:
            was_ready=self.table.get_attribute('data-state')=='ready'
            self.expr.fill(expr)
            if was_ready:self.stale()
        expect(self.expr).to_have_value(expr)
        self.tap('#firePreview')
        expect(self.table).to_have_attribute('data-state','ready')
        expect(self.rows).to_have_count(8)
        data=self.rows.evaluate_all('es => es.map(e=>[e.dataset.vector,e.dataset.expected,e.dataset.actual])')
        assert data==[[str(i+1),want,got] for i,(want,got) in enumerate(zip(WANT,TABLES[expr]))],(expr,data)
        expect(self.explain).to_be_visible()
        expect(self.table).to_contain_text('未运行仿真')
        expect(self.table).to_contain_text('组号')
        visible=self.rows.evaluate_all('xs=>xs.map(e=>Array.from(e.children,c=>c.textContent))')
        bad=[]
        for i,(wanted,actual) in enumerate(zip(WANT,TABLES[expr]),1):
            status='一致' if actual==wanted else '误放行' if actual=='1' else '漏计'
            if wanted!=actual:bad.append(i)
            assert visible[i-1]==[str(i),*format(i-1,'03b'),wanted,actual,status],visible[i-1]
        expect(self.table.locator('[aria-pressed="true"]')).to_have_attribute('data-vector',str(bad[0] if bad else 8))
        expect(self.table).to_contain_text(f'有 {len(bad)} 组' if bad else '8 组都')
        self.safety()

    def inspect(self,n):
        row=self.q(f'#fireTable [data-vector="{n}"]')
        self.tap(row)
        text=self.explain.inner_text()
        assert re.search(r'第\s*'+str(n)+r'\s*组',text),(n,text)
        expect(row).to_have_attribute('aria-pressed','true')
        readings=self.q('#fireExplain .row code').evaluate_all("""es=>es.map(e=>{
           const r=document.createRange();r.selectNodeContents(e)
           return [e.innerText,r.getClientRects().length,e.scrollWidth<=e.clientWidth+1]
        })""")
        assert len(readings)==3 and all(lines==1 and fits for _,lines,fits in readings),readings
        for k,v in zip(('rst_n','valid','ready'),format(n-1,'03b')):
            assert k+' = '+v in text,(n,text)
        want,got=row.get_attribute('data-expected'),row.get_attribute('data-actual')
        if want!=got:
            assert ('漏计' if want=='1' else '误放行') in text,(n,text)
        self.safety()
        return text

    def explore(self):
        self.start()
        self.preview(STARTER,example=True)
        self.shot('after-preview')
        self.snap('starter','#fireTable')
        print(self.w,'starter',self.inspect(4),flush=True)
        self.snap('starter-detail','#fireExplain')
        self.preview(INVERT)
        print(self.w,'inverted',self.inspect(8),flush=True)
        self.snap('missed','#fireExplain')
        self.inspect(4)
        self.preview(OR)
        for n in range(1,9):
            self.inspect(n)
        self.inspect(5)
        assert self.q('.fireSteps code').all_text_contents()==['0 && 0 → 0','1 || 0 → 1']
        self.snap('precedence','#fireExplain')
        self.preview('(rst_n || valid) && ready')
        self.inspect(5)
        assert self.q('.fireSteps code').all_text_contents()==['1 || 0 → 1','1 && 0 → 0']
        self.preview('rst_n && (valid || ready)')
        self.preview(FIX)
        self.inspect(8)
        self.snap('right','#fireTable')
        self.tap('[data-fire-back]')
        expect(self.expr).to_be_focused()
        expect(self.expr).to_be_in_viewport()
        self.tap('[data-fire-close]')
        expect(self.table).to_have_attribute('data-state','empty')
        expect(self.rows).to_have_count(0)
        expect(self.expr).to_have_value(FIX)
        self.safety()
        self.preview('!(!rst_n || !valid || !ready)')
        self.preview('0')
        self.preview('1')
        if self.w==1440:
            for expr in list(TABLES)[9:-2]:
                self.preview(expr)
        print('PASS',self.w,'truth tables, row selection, reset, precedence, constants, no credit',flush=True)

    def boundaries(self):
        for expr in (NEST,LIMIT):
            self.preview(expr)
        for expr in (TOO_DEEP,TOO_LONG,*NONSPACE):
            self.expr.fill(expr)
            self.tap('#firePreview')
            expect(self.table).to_have_attribute('data-state','error')
            expect(self.rows).to_have_count(0)
            expect(self.explain).to_have_count(0)
            expect(self.table).to_contain_text('12' if expr==TOO_DEEP else '96' if expr==TOO_LONG else '无法推演')
            self.safety()
        self.preview('  rst_n&&\n(valid\t&&ready) ')
        print('PASS',self.w,'12/13 nesting, 96/97 tokens, ordinary whitespace and invalid separators',flush=True)

    def edits(self):
        self.expr.fill(FIX)
        self.tap('#firePreview')
        expect(self.table).to_have_attribute('data-state','ready')
        self.expr.press('End')
        self.tap('[data-insert="||"]')
        expect(self.expr).to_have_value(FIX+'||')
        self.stale()
        self.snap('stale','#fireTable')
        self.tap('#undoExpr')
        expect(self.expr).to_have_value(FIX)
        self.preview(FIX,example=True)
        self.tap('#restoreExpr')
        expect(self.expr).to_have_value(STARTER)
        self.stale()
        self.preview(STARTER,example=True)
        self.expr.press('Home')
        self.tap('[data-insert="rst_n"]')
        self.stale()
        for expr in (INVALID if self.w==1440 else INVALID[:5]+INVALID[7:9]):
            self.expr.fill(expr)
            self.tap('#firePreview')
            expect(self.table).to_have_attribute('data-state','error')
            assert not self.q('#fireTable [data-vector]:visible:not(:disabled)').count()
            expect(self.table).to_contain_text('无法推演')
            expect(self.explain).to_have_count(0)
            expect(self.expr).to_have_value(expr)
            self.safety()
            if expr=='valid & ready':self.snap('unsupported','#fireTable')
        self.preview(FIX)
        self.tap('#writeSV a[href^="#/lesson/handshake"]')
        self.ready('lesson/handshake')
        self.href('#coBack a',WORK)
        self.snap('principle','#coBack')
        self.tap('#main a[href^="#/workshop/fire"]')
        self.ready(ROUTE)
        self.href('#coBack a',WORK)
        expect(self.expr).to_have_value(FIX)
        self.preview(FIX,example=True)
        print('PASS',self.w,'return from handshake lesson retains portfolio and expression',flush=True)
        self.p.reload()
        self.ready(ROUTE)
        expect(self.expr).to_have_value(FIX)
        self.safety()
        self.href('#coBack a',WORK)
        self.tap('#coBack a')
        self.ready(WORK)
        expect(self.q('#coDraft')).to_have_value(NOTE)
        expect(self.q('#coPins')).to_contain_text('L33')
        self.tap('#coWorkshop a')
        self.ready(ROUTE)
        expect(self.expr).to_have_value(FIX)
        print('PASS',self.w,'search aliases, optional day 5 task and return, preserved draft and pin',flush=True)
        self.tap('#main a[href="#/workshop/write-hit"]')
        self.ready('workshop/write-hit')
        assert not self.q('#firePreview,#fireTable').count()
        for route in ('workshop/fire/core-1-4','workshop/write-hit/core-1-5'):
            self.p.goto(self.base+'#/'+route)
            self.ready(route)
            assert not self.q('#coBack').count(),route
        assert not self.errors,self.errors
        print('PASS',self.w,'edits, stale, invalid and unsupported syntax, reload, next question, GET only',flush=True)


def main():
    options=argparse.ArgumentParser(description=__doc__)
    options.add_argument('--width',type=int,choices=(320,390,1440))
    options.add_argument('--shots',type=Path)
    args=options.parse_args()
    args.preview=None
    if args.shots:args.shots.mkdir(exist_ok=True,parents=True)
    with site() as base,sync_playwright() as pw:
        db=json.load(urlopen(base+'api/library',timeout=25))
        confirm_spec(db)
        b=pw.chromium.launch(channel='chrome')
        try:
            for w in ([args.width] if args.width else (320,390,1440)):
                s=Student(b,base,db,w,args)
                try:
                    s.explore()
                    s.boundaries()
                    s.edits()
                except Exception:
                    print('Failure',w,s.p.url,s.errors,flush=True)
                    if s.q('#fireTable').count():print(s.q('#fireTable').inner_text()[:800],flush=True)
                    s.shot('failure')
                    raise
                finally:
                    s.ctx.close()
        finally:
            b.close()


if __name__=='__main__':
    main()
