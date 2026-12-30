"""Fresh profiles, UI-only progress, next-day reopen. A local server denies all POSTs."""
import argparse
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


@contextmanager
def site():
    class GETOnly(server.App):
        def do_POST(self):
            self.reject_post(405)
        def log_message(self, *args):
            pass
    with tempfile.TemporaryDirectory(prefix='ic-journey-') as tmp, server.make_server(0, Path(tmp)) as srv:
        srv.RequestHandlerClass = GETOnly
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            yield f'http://127.0.0.1:{srv.server_port}/'
            assert not srv.batches.history()
        finally:
            srv.shutdown()
            t.join(5)


class Session:
    def __init__(self, browser, base, db, width, args):
        self.base, self.db, self.w, self.args = base, db, width, args
        self.edge = next(x for c in db['chapters'] for x in c['lessons'] if x['id']=='edge')['quiz']['answer']
        self.errors = []
        self.mobile = width < 600
        self.ctx = browser.new_context(viewport={'width':width, 'height':{320:640,390:790,1440:650}[width]},
                                       is_mobile=self.mobile, has_touch=self.mobile,
                                       timezone_id='Asia/Shanghai', locale='zh-CN')
        self.ctx.route('**/*', self.get)
        self.open_day(4)

    def get(self, route):
        req = route.request
        if req.method != 'GET' or not req.url.startswith(self.base):
            self.errors.append(req.method+' '+req.url)
            return route.abort()
        name = req.url[len(self.base):]
        if self.args.preview and name in ('app.js','core.js','study.js'):
            return route.fulfill(path=self.args.preview/name, content_type='application/javascript')
        route.continue_()

    def set_clock(self, day, minute=0):
        self.ctx.clock.set_fixed_time(f'2027-01-{day:02}T09:{minute:02}:00+08:00')

    def open_day(self, day):
        if self.ctx.pages:
            self.p.close()
        self.set_clock(day)
        self.p = self.ctx.new_page()
        self.p.on('pageerror', lambda e: self.errors.append(str(e)))
        self.p.set_default_timeout(6500)
        self.q = self.p.locator
        self.p.goto(self.base)
        self.ready('home')

    def ready(self, path):
        name = '/'.join(path.split('/')[:2])
        self.q('#main[data-route="'+name+'"]').wait_for()
        if name.startswith('core/'):
            _, n, i, *_ = path.split('/')
            self.q(f'#coToday[data-co="{int(n)-1}.{int(i)-1}"]').wait_for()
            if self.db['core'][int(n)-1]['days'][int(i)-1].get('source'):
                self.q('#coSource[data-status=ready]').wait_for()
        self.p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), self.p.url
        assert not self.errors, self.errors

    def shot(self, name):
        if self.args.shots:
            self.p.screenshot(path=self.args.shots/f'{self.w}-{name}.png', animations='disabled')

    def tap(self, target):
        el = self.q(target).first if isinstance(target, str) else target
        (el.tap if self.mobile else el.click)()

    def link(self, path):
        self.tap(f'#main a[href="#/{path}"]:visible')
        self.ready(path)

    def home(self):
        if self.mobile:
            self.tap('#header [data-action="menu"]')
        self.tap('#side a[href="#/home"]')
        self.ready('home')

    def href(self, selector, path):
        actual = self.q(selector).first.get_attribute('href')
        assert actual=='#/'+path, (self.w, self.p.url, selector, actual, path)

    def hero(self, path):
        self.href('.hero a.primary', path)

    def begin(self):
        self.tap('.hero a.primary')

    def edge_done(self):
        self.ready('lesson/edge')
        self.tap('[data-action="edgeFlip:2"]')
        self.set_clock(4, 12)
        self.tap(f'#quiz [data-action="answer:{self.edge}"]')
        expect(self.q('#quiz .feedback.right')).to_be_visible()

    def plan(self):
        self.link('study')
        for title in ('30 分钟','读源码与实测日志','启用计划'):
            self.tap(self.p.get_by_role('button', name=title, exact=True))
        self.q('.stAgenda').wait_for()

    def mark(self):
        self.tap('#coMark [data-core=mark]')

    def stored(self):
        return json.loads(self.p.evaluate('localStorage.getItem("ic-academy.v1")'))


def browse(s):
    s.hero('lesson/edge')
    expect(s.q('.dial strong')).to_have_text('0%')
    s.link('core')
    s.home()
    s.hero('lesson/edge')
    s.link('core')
    s.link('core/1/1')
    s.home()
    s.hero('lesson/edge')
    s.begin()
    s.edge_done()
    s.home()
    s.hero('first')
    s.link('core/1/1')
    s.link('core/1/4')
    s.tap('[data-core=write]')  # Merely scrolling to the editor is not writing.
    s.open_day(5)
    s.hero('first')
    assert not s.stored()['core']['work']
    s.shot('browse-only')


def portfolio(s):
    s.link('core')
    s.link('core/1/1')
    s.link('lesson/edge/core-1-1')
    s.edge_done()
    s.link('core/1/1')
    s.tap('[data-core=write]')
    draft = '第 3 拍 D 改为 0，上升沿前取旧 Q，更新后 Q 为 0。'
    s.q('#coDraft').fill(draft)
    s.home()
    s.hero('core/1/1')
    s.begin()
    s.ready('core/1/1')
    s.mark()
    s.set_clock(4, 20)
    s.open_day(5)
    day2 = 'core/1/2'
    s.hero(day2)
    s.href('.stBanner a[href^="#/core"]', day2)
    s.shot('marked-step')
    s.begin()
    s.ready(day2)
    expect(s.q('#coDraft')).to_have_value(draft)
    expect(s.q('#coMark')).to_contain_text('我已完成')
    s.link('core')
    s.href('.coHero a.primary', day2)
    s.href('.coItem', day2)
    s.tap('.coItem')
    s.ready(day2)
    s.mark()
    s.link('core/1/5')
    s.mark()
    s.home()
    s.hero('core/1/3')  # Wrap to the first unfinished day.
    s.begin()
    s.ready('core/1/3')
    s.mark()
    s.link('core/1/4')
    s.mark()
    s.home()
    landing = 'core/1/5/finish'
    s.hero(landing)
    s.href('.stBanner a[href^="#/core"]', landing)
    s.shot('pending-self-check')
    s.begin()
    s.ready(landing)
    expect(s.q('#coQuiz')).to_be_in_viewport()
    s.shot('finish-check')
    s.link('core')
    s.href('.coHero a.primary', landing)
    s.href('.coItem', landing)
    s.link('core/2/1')  # Browsing a different unit must not discard a pending self-check.
    s.home()
    s.hero(landing)
    s.begin()
    s.ready(landing)
    state = s.stored()
    saved = state['core']['work']['0']
    assert sorted(saved['days'])==list(range(5)) and saved['draft']==draft
    assert not saved['pins'] and saved['answer'] is None and not saved['checks'] and not saved['defense']
    assert not any(state.get(k) for k in ('works','checks','predict','ran'))
    assert list(state['done'])==['edge']
    s.tap(f'#coQuiz [data-core="answer:{s.db["core"][0]["quiz"]["answer"]}"]')
    s.home()
    s.hero(landing)
    s.begin()
    s.ready(landing)
    expect(s.q('#coEditor h2')).to_be_in_viewport()
    s.mark()  # Explicit undo stays available.
    s.home()
    s.hero('core/1/5')
    s.plan()
    s.home()
    s.hero('study/review/edge')
    s.href('.stBanner a[href^="#/core"]', 'core/1/5')
    s.shot('daily-priority')


def schedule(s):
    s.plan()
    s.tap('#main a[href^="#/lesson/edge/study-"]')
    s.edge_done()
    s.tap('#quiz .feedback.right .quizReturn')
    s.ready('study')
    s.link('first')
    s.set_clock(4, 20)
    for key, value in [('ns',100),('ew',100),('next',None),('obs',7),
                       ('next',None),('toggle',1),('toggle',2),('next',None)]:
        s.tap(f'[data-fc="{key}"]'+(f'[data-value="{value}"]' if value is not None else ''))
    s.q('[data-fc="export"]').wait_for()
    s.home()
    s.shot('day1-20min')
    s.hero('study')
    expect(s.q('.hero')).to_contain_text('20 分钟')
    expect(s.q('.hero')).to_contain_text('下个新任务')
    expect(s.q('.stBanner')).to_contain_text('日程已做 2 项')
    expect(s.q('.stBanner')).to_contain_text('找错记录已保存')
    expect(s.q('.dial strong')).to_have_text('<1%')
    expect(s.q('.numbers')).to_contain_text('全站课时')
    assert 0<s.q('.dial').evaluate("e=>parseFloat(e.style.getPropertyValue('--done'))")<1
    s.open_day(5)
    s.shot('day2-review')
    s.hero('study/review/edge')
    expect(s.q('.hero')).to_contain_text('换题回忆')
    expect(s.q('.hero')).to_contain_text('不重复计课时')
    s.begin()
    s.ready('study/review/edge')
    expect(s.q('.stPrompt')).to_contain_text('换个场景')
    s.tap(f'[data-study="answer:edge:{s.db["revisit"]["edge"]["answer"]}"]')
    s.q('.stFeedback[data-correct="true"]').wait_for()
    s.home()
    s.shot('day2-new')
    assert s.q('.hero a.primary').get_attribute('href').startswith('#/lesson/binary/study-')
    state = s.stored()
    assert list(state['done'])==['edge'] and state['first']['solved']
    assert not state['ran'] and state['study']['reviews']['2027-01-05']==1
    expect(s.q('.dial strong')).to_have_text('<1%')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--preview', type=Path, help='Optional isolated folder containing the three candidate JS files')
    p.add_argument('--shots', type=Path)
    p.add_argument('--widths', nargs='+', type=int, default=[320,390,1440])
    args = p.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with site() as base, sync_playwright() as pw:
        db = json.load(urlopen(base+'api/library'))
        browser = pw.chromium.launch(channel='chrome')
        for w in args.widths:
            for case in (browse, portfolio, schedule):
                s = Session(browser,base,db,w,args)
                try:
                    case(s)
                    assert not s.errors, s.errors
                    print('PASS',w,case.__name__,flush=True)
                except Exception:
                    s.shot('failed-'+case.__name__)
                    raise
                finally:
                    s.ctx.close()
        browser.close()
    print('PASS journey | browser profiles isolated | no POST')


if __name__=='__main__':
    main()
