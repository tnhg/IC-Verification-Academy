"""Inspect the three short comparisons on week 6. Only archived evidence and isolated browser data.

Run python tests/bridge_ui.py [--shots DIR] [--port PORT].
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True
@contextmanager
def site(port):
    if port is not None:
        yield f"http://127.0.0.1:{port}/"
        return
    import server

    class Reader(server.App):
        def do_POST(self):
            return self.reject_post(405)
        def log_message(self,*args):
            pass

    with tempfile.TemporaryDirectory(prefix="ic-bridge-") as folder, server.make_server(0,Path(folder)) as service:
        service.RequestHandlerClass=Reader
        worker=threading.Thread(target=service.serve_forever,daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}/"
            assert not service.batches.history()
        finally:
            service.shutdown()
            worker.join(5)


class Visit:
    def __init__(self, browser, base, width, shots, errors, damage=None):
        self.base, self.width, self.shots = base,width,shots
        self.damage, self.changed = damage,False
        touch=width<600
        self.ctx=browser.new_context(color_scheme="dark" if width==390 else "light",viewport={"width":width,"height":650 if width!=390 else 790},
            has_touch=touch,is_mobile=touch,locale="zh-CN",timezone_id="Asia/Shanghai")
        self.page=self.ctx.new_page()
        self.page.set_default_timeout(7000)
        self.page.on("pageerror",lambda e:errors.append(f"{width} page error {e}"))
        self.q=self.page.locator
        def guard(route):
            req=route.request
            if req.method!="GET" or not req.url.startswith(self.base):
                errors.append(req.method+" "+req.url)
                return route.abort()
            if damage and req.url==base+"api/text/"+damage[0]:
                result=route.fetch()
                data=result.json()
                altered=damage[1](data["text"])
                assert altered!=data["text"]
                data["text"]=altered
                self.changed=True
                return route.fulfill(response=result,json=data)
            route.continue_()
        self.page.route("**/*",guard)

    def tap(self,css):
        x=self.q(css)
        (x.tap if self.width<600 else x.click)()

    def shot(self, tag, css):
        if not self.shots:
            return
        self.shots.mkdir(exist_ok=True,parents=True)
        self.q(css).evaluate("el=>el.scrollIntoView({block:'center'})")
        self.page.screenshot(path=self.shots/f"{self.width}-{tag}.png",animations="disabled")

    def arrive(self):
        self.q('#main[data-route="weeks/6"]').wait_for()
        state="error" if self.damage else "ready"
        self.q(f'#weekBridge[data-state={state}]').wait_for()
        if self.damage:
            assert self.changed
            expect(self.q("#weekBridge [role=alert]")).to_be_visible()
            assert not self.q("#weekBridge :is(button,details)").count()
            expect(self.q("#work")).to_be_editable()
        else:
            expect(self.q('#weekBridge')).to_have_attribute("data-done","0")
            expect(self.q('#weekBridge')).to_have_attribute("data-step","1")
            assert not self.q('#wbGuide').evaluate("e=>e.open")
        self.fit()

    def fit(self):
        assert self.page.evaluate("""()=>{
           const lab=document.querySelector('#weekBridge')
           return document.documentElement.scrollWidth<=innerWidth+1 && lab.scrollWidth<=lab.clientWidth+1 &&
           [...lab.querySelectorAll('code,button,summary,.wbPiece')].every(e=>!e.clientWidth||
               (e.scrollWidth<=e.clientWidth+1&&(!e.matches('button,summary')||e.clientHeight>=40)))
        }"""),self.width

    def untouched(self):
        return self.page.evaluate("""()=>{
          const s=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
          return [s.works,s.checks,s.ran,s.predict,s.done,s.analysis,s.wrong,s.assembly]
        }""")

    def inspect(self, originals):
        self.page.goto(self.base+'#/weeks/6')
        self.arrive()
        self.shot('intro','#weekBridge')
        work=self.q('#work')
        if self.width==320:
            work.fill("保留我的输入\n观察命令 → 等待结果")
        before=work.input_value()
        state=self.untouched()
        self.tap('#wbGuide > summary')
        self.fit()
        stages=(
            (1,'memuvm-path','MISSING_SAMPLE','samples=3'),
            (2,'memuvm-reset','138','checked_ops=138'),
            (0,'uvm-fifo','pending=0','scoreboard_h.cmd_f.analysis_export'))
        for i,(correct,lesson,feedback,needle) in enumerate(stages,1):
            self.q(f'#weekBridge[data-step="{i}"]').wait_for()
            assert self.q("#wbCard [data-wb-answer]").count()==3
            assert self.q("#wbFeedback").get_attribute("data-result")=="new"
            assert not self.q('#wbEvidence').count()
            expect(self.q('.wbFoot a')).to_have_attribute("href",f"#/lesson/{lesson}/week-6")
            for wrong in range(3):
                if wrong==correct:continue
                self.tap(f'[data-wb-answer="{wrong}"]')
                expect(self.q('#wbFeedback')).to_have_attribute("data-result","retry")
                assert self.q("#wbFeedback").inner_text().strip()
                assert not self.q('#wbWrite,#wbNext').count()
                expect(self.q('#weekBridge')).to_have_attribute("data-done",str(i-1))
                self.fit()
            self.tap(f'[data-wb-answer="{correct}"]')
            expect(self.q('#wbFeedback')).to_have_attribute("data-result","right")
            expect(self.q('#wbFeedback')).to_contain_text(feedback)
            expect(self.q('#weekBridge')).to_have_attribute("data-done",str(i))
            self.shot('answer-'+str(i),'#wbFeedback')
            self.tap('#wbEvidence > summary')
            assert needle in self.q('#wbEvidence').inner_text()
            snippets=self.q('.wbPiece').evaluate_all("""els=>els.map(el=>[
               el.querySelector("small").textContent,[...el.querySelectorAll("div")].map(line=>[
                 Number(line.querySelector("i").textContent.slice(1)),line.querySelector("code").textContent])])""")
            assert len(snippets)==(3,2,5)[i-1]
            for path,rows in snippets:
                assert len(rows)>=2
                for line,text in rows:
                    assert text==originals[path][line-1],(path,line,text)
            self.fit()
            self.shot("original-"+str(i),".wbPiece:first-of-type")
            self.tap('#wbEvidence > summary')
            if i<3:self.tap("#wbNext")
        self.tap('[data-wb-step="2"]')
        expect(self.q("[data-wb-answer='2']")).to_have_attribute("aria-pressed","true")
        self.tap('[data-wb-answer="1"]')
        assert not self.q('#wbWrite').count()
        expect(self.q("#weekBridge")).to_have_attribute("data-done","2")
        self.tap('[data-wb-answer="2"]')
        self.tap("#wbWrite")
        expect(work).to_be_focused()
        assert work.input_value()==before
        assert self.untouched()==state
        self.tap("#wbGuide > summary")
        self.tap("#wbGuide > summary")
        expect(self.q('#weekBridge')).to_have_attribute("data-done","3")
        self.tap('.wbFoot a')
        self.q('#main[data-route="lesson/memuvm-reset"]').wait_for()
        self.tap('#weekBack a')
        self.arrive()
        self.tap("#wbGuide > summary")
        self.tap('[data-wb-step="3"]')
        expect(self.q('#weekBridge')).to_have_attribute("data-step","3")
        self.page.reload()
        self.arrive()
        assert work.input_value()==before
        print(f"PASS {self.width}px: 3 stations, corrections, exact evidence, week return and work isolation",flush=True)


def run(base,shots):
    with urlopen(base+'api/library',timeout=20) as req:
        db=json.load(req)
    projects={p['id']:p for p in db['projects']}
    ram=db['assembly']
    files={c['log']:c['key'] for c in ram['cases'] if c['id'] in ('normal','drop')}
    files[ram['source']]=ram['sourceKey']
    files['logs/alu.log']=projects['uvm-alu']['logKey']
    rest={'logs/seed-1.log','vendor/memuvm/tb/mem_pkg.sv','alu/tb/alu_if.sv','alu/tb/alu_classes/env.svh',
          'alu/tb/alu_classes/scoreboard.svh','checks/alu.sv'}
    files.update({f['path']:f['key'] for key in ('memuvm','uvm-alu') for f in projects[key]['files'] if f['path'] in rest})
    assert len(files)==10
    originals={}
    for path,key in files.items():
        with urlopen(base+'api/text/'+key,timeout=20) as req:originals[path]=json.load(req)['text'].splitlines()
    invalid=(
        ('early-drop','logs/drop.log','compared=3','compared=4'),
        ('read-sampling','vendor/memuvm/tb/mem_pkg.sv','#1ps;','#2ps;'),
        ('wrong-count','logs/seed-1.log','checked_ops=138','checked_ops=143'),
        ('different-case','logs/alu.log','Running test add_test','Running test random_test'),
        ('different-source','alu/tb/alu_classes/env.svh','scoreboard_h.cmd_f','other_h.cmd_f'),
        ('truncated','checks/alu.sv','endmodule',''))
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            v=Visit(browser,base,width,shots,errors)
            try:v.inspect(originals)
            finally:v.ctx.close()
        for i,(case,path,old,new) in enumerate(invalid):
            v=Visit(browser,base,320,shots,errors,(files[path],lambda s:s.replace(old,new,1)))
            try:
                v.page.goto(base+'#/weeks/6')
                v.arrive()
                if not i:v.shot('invalid','#weekBridge')
                print("PASS rejected",case,flush=True)
            finally:v.ctx.close()
        browser.close()
    assert not errors,errors
    print('PASS three-environment bridge without simulations')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
