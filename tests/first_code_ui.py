"""First editable SV expression. Uses real Icarus for two runs in each fresh Chrome profile."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import threading

ROOT=next(d for d in Path(__file__).resolve().parents if (d/'server.py').is_file())
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True
from playwright.sync_api import sync_playwright, expect
import server


@contextmanager
def site():
    class WorkshopOnly(server.App):
        def do_POST(self):
            if self.path!='/api/judge':
                return self.reject_post(405)
            return super().do_POST()
        def log_message(self,*args):
            pass

    with tempfile.TemporaryDirectory(prefix='ic-workshop-') as tmp, server.make_server(0,Path(tmp)) as srv:
        srv.RequestHandlerClass=WorkshopOnly
        worker=threading.Thread(target=srv.serve_forever,daemon=True)
        worker.start()
        try:
            yield f'http://127.0.0.1:{srv.server_port}/'
            assert not srv.batches.history()
        finally:
            srv.shutdown()
            worker.join(5)


class Student:
    def __init__(self, browser, url, width, args):
        self.url,self.w,self.args=url,width,args
        self.errors=[]
        self.touch=width<600
        self.ctx=browser.new_context(viewport={'width':width,'height':{320:640,390:790,1440:690}[width]},
                                     is_mobile=self.touch,has_touch=self.touch,locale='zh-CN')
        self.p=self.ctx.new_page()
        self.p.set_default_timeout(8000)
        self.p.on('pageerror',lambda err:self.errors.append(str(err)))
        self.p.route('**/*',self.guard)
        self.q=self.p.locator

    def guard(self,route):
        req=route.request
        path=req.url[len(self.url):]
        if not req.url.startswith(self.url) or not (req.method=='GET' or
                req.method=='POST' and path=='api/judge' and req.post_data_json['id']=='fire'):
            self.errors.append(req.url)
            return route.abort()
        if self.args.preview and path=='':
            result=route.fetch()
            page=result.text().replace((ROOT/'web/workshop.css').read_text('utf8'),
                                     (self.args.preview/'workshop.css').read_text('utf8'))
            return route.fulfill(response=result,body=page)
        if self.args.preview and path in ('app.js','search.js','workshop.js','workshop.css'):
            return route.fulfill(path=self.args.preview/path,content_type='text/css' if path.endswith('css') else 'text/javascript')
        route.continue_()

    def click(self,selector):
        e=self.q(selector).first
        (e.tap if self.touch else e.click)()

    def fit(self):
        assert not self.errors,self.errors
        assert self.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),self.p.url

    def shot(self,name,sel=None):
        if sel:
            self.q(sel).first.evaluate("e=>e.scrollIntoView({block:'center'})")
        self.fit()
        if self.args.shots:
            self.p.screenshot(path=self.args.shots/f'{self.w}-{name}.png',animations='disabled')

    def step(self,name):
        expect(self.q('#fireGuide')).to_have_attribute('data-step',name)
        self.fit()

    def run(self,status):
        with self.p.expect_response(self.url+'api/judge',timeout=40000) as req:
            self.click('#judge')
        r=req.value
        info=r.json()
        print(self.w,r.status,info.get('error',info.get('output','')).strip(),flush=True)
        assert r.status==status,(r.status,info)
        expect(self.q('#judge')).to_be_enabled()
        return info

    def inspect(self):
        self.p.goto(self.url)
        self.q('#main[data-route=home]').wait_for()
        if self.w==390:
            self.click('#header [data-action=theme]')
            self.q('html.dark').wait_for()
        if self.touch:
            self.click('#header [data-action=menu]')
        self.click('#side a[href="#/practice"]')
        self.q('#main[data-route=practice]').wait_for()
        entry='#firstCodeEntry a[href="#/workshop/fire"]'
        expect(self.q(entry)).to_be_in_viewport()
        assert not self.q('#main textarea').count()
        self.shot('start')
        self.click(entry)
        self.q('#main[data-route="workshop/fire"]').wait_for()
        self.step('starter')
        self.shot('guide')
        self.click('#header [data-action=search]')
        for term in ('改代码','写代码','修改代码','写 SV','上机','编译','运行代码'):
            self.q('#query').fill(term)
            expect(self.q('#matches a[href^="#/workshop/"]').first).to_have_attribute('href','#/workshop/fire')
            if term=='改代码':
                self.shot('search')
                assert self.q('#matches a').first.get_attribute('href')=='#/workshop/fire'
        self.click('#dialog [data-action=close]')
        self.click('#fireJump')
        expect(self.q('#expr')).to_be_in_viewport()
        expect(self.q('#judge')).to_be_in_viewport()
        expect(self.q('#expr')).to_have_value('valid && ready')
        self.shot('entry')
        first=self.run(200)
        assert first['total']==8 and first['errors']==1 and first['positives']==1
        assert first['misses']==[dict(index=4,rst_n='0',valid='1',ready='1',want='0',got='1')]
        self.step('miss')
        self.click('#fireJump')
        expect(self.q('#counterExample')).to_be_in_viewport()
        self.shot('counter')
        self.click('#fireRetry')
        expect(self.q('#expr')).to_be_in_viewport()
        self.q('#expr').fill('valid = ready')
        self.step('draft')
        self.run(400)
        self.step('error')
        expect(self.q('#judgeError')).to_contain_text('赋值')
        self.click('#fireLocate')
        expect(self.q('#expr')).to_be_focused()
        assert self.q('#expr').evaluate('x=>[x.selectionStart,x.selectionEnd]')==[6,7]
        self.shot('selected')
        self.q('#expr').fill('rst_n && valid && ready')
        self.step('draft')
        assert not self.q('#fireLocate').count()
        last=self.run(200)
        assert last['total']==8 and last['errors']==0 and last['positives']==1
        self.step('pass')
        green=self.q('.judgeReceipt.success').evaluate('el=>getComputedStyle(el).backgroundColor')
        self.shot('verified','.judgeReceipt')
        self.p.reload()
        self.step('pass')
        self.q('#expr').fill('(rst_n && valid && ready')
        self.run(400)
        self.step('error')
        expect(self.q('#judgeError')).to_contain_text('未闭合')
        expect(self.q('#judgeVersion')).to_contain_text('等待验证')
        expect(self.q('#fireFollow')).to_be_hidden()
        self.q('.judgeReceipt.firePast').wait_for()
        assert self.q('.judgeReceipt.firePast').evaluate('el=>getComputedStyle(el).backgroundColor')!=green
        self.shot('old-pass','#judgeError')
        self.click('#fireLocate')
        assert self.q('#expr').evaluate('x=>[x.selectionStart,x.selectionEnd]')==[0,1]
        self.q('#expr').press('Backspace')
        self.step('pass')
        self.click('#fireJump')
        expect(self.q('#fireFollow a')).to_be_in_viewport()
        self.click('#fireFollow a')
        self.q('#main[data-route="workshop/write-hit"]').wait_for()
        assert not self.q('#fireGuide').count()
        self.click('#header [data-action=search]')
        self.q('#query').fill('改代码')
        self.click('#matches a[href="#/workshop/fire"]')
        self.step('pass')
        state=self.p.evaluate('JSON.parse(localStorage.getItem("ic-academy.v1"))')
        assert state['predict']=={'fire':True} and not state['wrong'] and not state['ran']
        assert state['judged']['fire']['expr']=='rst_n && valid && ready'
        print('PASS',self.w,'| find editor | 1 / 8 miss | locate 2 errors | verified 8 / 8 | restored | next exercise')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--preview',type=Path,help='Overlay candidate JS and CSS files without touching the installed site')
    ap.add_argument('--shots',type=Path)
    args=ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
    with site() as url, sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            trial=Student(browser,url,width,args)
            try:
                trial.inspect()
                assert not trial.errors,trial.errors
            except Exception:
                if args.shots:
                    trial.p.screenshot(path=args.shots/f'{width}-failure.png')
                raise
            finally:
                trial.ctx.close()
        browser.close()


if __name__=='__main__':
    main()
