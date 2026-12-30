"""UI-only test for archived RAM UVM assembly. No XSim, project runner or shared browser profile.

Run python tests/assembly_ui.py [--port N] [--shots DIR].
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

ROOT=next(d for d in Path(__file__).resolve().parents if (d/"server.py").is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
PICKS=((1,0),(2,1),(1,0),(0,1))
MODES=("normal","unwired","early","drop")
HEIGHT={320:640,390:790,1440:650}


@contextmanager
def site(port):
    if port is not None:
        yield f"http://127.0.0.1:{port}/"
        return
    import server
    class GetOnly(server.App):
        def do_POST(self):
            return self.reject_post(405)
        def log_message(self,*args):
            pass

    with tempfile.TemporaryDirectory(prefix="ic-assembly-") as folder, server.make_server(0,Path(folder)) as srv:
        srv.RequestHandlerClass=GetOnly
        worker=threading.Thread(target=srv.serve_forever,daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{srv.server_port}/"
            assert not srv.batches.history()
        finally:
            srv.shutdown()
            worker.join(5)


class Walk:
    def __init__(self,browser,base,width,shots,manifest,errors,bad_key=None):
        self.base,self.width,self.shots,self.data=base,width,shots,manifest
        self.ctx=browser.new_context(viewport={"width":width,"height":HEIGHT[width]},locale="zh-CN",
            has_touch=width<600,is_mobile=width<600,timezone_id="Asia/Shanghai",accept_downloads=True)
        self.page=self.ctx.new_page()
        self.page.set_default_timeout(7500)
        self.page.on("pageerror",lambda err:errors.append(f"{width}px {err}"))
        self.q=self.page.locator
        self.damaged=False
        def only_read(route):
            req=route.request
            if req.method!="GET" or not req.url.startswith(base):
                errors.append(f"Unexpected {req.method} {req.url}")
                return route.abort()
            if bad_key and req.url==base+"api/text/"+bad_key:
                response=route.fetch()
                body=response.json()
                # Change a character without deleting any events or changing signal names.
                body["text"]=" "+body["text"]
                self.damaged=True
                return route.fulfill(response=response,json=body)
            route.continue_()
        self.page.route("**/*",only_read)

    def go(self,route):
        self.page.goto(self.base+"#/"+route)

    def tap(self,css):
        x=self.q(css)
        (x.tap if self.width<600 else x.click)()

    def shot(self,tag,selector=None):
        if self.shots:
            self.shots.mkdir(parents=True,exist_ok=True)
            if selector:
                self.q(selector).evaluate("e=>e.scrollIntoView({block:'center'})")
            self.page.screenshot(path=self.shots/f"{self.width}-{tag}.png",animations="disabled")

    def fit(self):
        assert self.page.evaluate("""()=>{
          const r=document.querySelector('#assembly')
          return document.documentElement.scrollWidth <= innerWidth+1 && r.scrollWidth<=r.clientWidth+1 &&
            [...r.querySelectorAll('button,fieldset,article')].every(e=>!e.clientWidth||e.scrollWidth<=e.clientWidth+1)
        }"""),(self.width,self.page.url,"overflow")

    def step(self,n):
        self.q(f'#assembly[data-state=ready][data-step="{n}"]').wait_for()
        self.fit()

    def count(self,n):
        expect(self.q("#asCount")).to_contain_text(f"已通过 {n} / 4 步")
        expect(self.q("#asCount")).to_contain_text("本页实跑 0 / 4 组")
        assert self.q("#asSave").is_disabled()==(n<4)
        assert self.q("#asDownload").is_disabled()==(n==0)

    def pick(self,a,b):
        for j,k in enumerate((a,b)):
            css=f'[data-pick="{j}-{k}"]'
            self.tap(css)
            expect(self.q(css)).to_have_attribute("aria-pressed","true")
        self.tap("#asCheck")

    def guide(self):
        source=(ROOT/"labs/firstuvm"/self.data["source"]).read_text(encoding="utf-8-sig").splitlines()
        logs=(ROOT/"labs/firstuvm/logs/normal.log").read_text(encoding="utf-8-sig").splitlines()
        def verify(c):
            a,b=c["line"],c["end"]
            shown=self.q("#asSource").text_content().splitlines()
            assert shown==[f"{j:3d}  {source[j-1]}" for j in range(a,b+1)],(a,b,shown[:1])
        assert len(self.data["components"])==9
        for c in self.data["components"]:
            self.tap(f'.asRefs [data-file="{c["id"]}"]')
            verify(c)
        self.tap("#asGuide summary")
        assert len(self.data["steps"])==12
        for j,c in enumerate(self.data["steps"]):
            css=f'#asGuide [data-line="{j}"]'
            self.tap(css)
            expect(self.q(css)).to_have_attribute("aria-pressed","true")
            verify(c)
            row=next(i for i,t in enumerate(logs,1) if t.startswith(c["anchor"]))
            expect(self.q("#asAnchor")).to_contain_text(f"L{row} {logs[row-1]}")
            if j==7:
                assert self.q("#asAnchor").evaluate("""e=>{
                  const r=e.getBoundingClientRect(), title=document.querySelector('#asRole').getBoundingClientRect()
                  return r.top>=title.bottom-1 && r.top-title.bottom<65
                }"""), "The selected log line is separated from the source heading"
                self.shot("guide","#asAnchor")
        self.tap("#asGuide summary")
        self.fit()

    def sample(self,n):
        self.tap(f'[data-sample="{n-1}"]')
        pair=self.q("#asPair article")
        normal=pair.first
        expect(normal).to_contain_text(self.data["cases"][0]["result"])
        if n==1:
            expect(normal).to_contain_text("Running test ram_test")
            expect(normal).to_contain_text("children=4")
            return
        bad=pair.last
        c=next(c for c in self.data["cases"] if c["id"]==MODES[n-1])
        expect(bad).to_contain_text(c["code"])
        expect(bad).to_contain_text(c["result"])
        if n==2:
            expect(bad).to_contain_text("driver=1 monitor=0")
            expect(bad).to_contain_text("未比较")
        if n==3:
            expect(normal).to_contain_text("LAB_COMPARE ns=37 n=3 want=c3 got=c3 bad=0")
            for s in ("35 ns","36 ns","37 ns","LAB_PIN ns=36 ra=1 rd=c3",
                      "LAB_MON ns=37 n=3 ra=1 rd=3c","LAB_COMPARE ns=37 n=3 want=c3 got=3c bad=1"):
                expect(bad).to_contain_text(s)
            self.shot("third-reading","#asPair article:last-child")
            self.tap('[data-sample="0"]')
            expect(bad).to_contain_text("rd=xx")
            self.tap('[data-sample="2"]')
            expect(bad).to_contain_text("35 ns")
        if n==4:
            expect(normal).to_contain_text("LAB_COMPARE ns=47 n=4 want=a5 got=a5 bad=0")
            expect(bad).to_contain_text("没有这一笔的采样记录")
            assert "LAB_MON ns=47" not in bad.inner_text()
        self.fit()

    def export(self,n):
        with self.page.expect_download() as info:
            self.tap("#asDownload")
        file=info.value
        assert file.suggested_filename.endswith(".md")
        md=file.path().read_text(encoding="utf-8-sig")
        assert self.data["sha"] in md and self.data["commit"] in md
        assert md.count("课程归档")==n and "本页本机重跑已核对" not in md
        for j,c in enumerate(self.data["cases"]):
            assert (c["result"] in md)==(j<n)
        return md.rstrip()

    def complete(self):
        self.go("weeks/5")
        field=self.q("#work")
        expect(field).to_be_visible()
        original=field.input_value()+"\n保留我的组件图和原始笔记。"
        field.fill(original)
        self.go("assemble")
        self.step(1)
        self.shot("first")
        for n,(a,b) in enumerate(PICKS,1):
            self.step(n)
            self.count(n-1)
            expect(self.q("#asCheck")).to_be_disabled()
            self.pick(0 if a else 1,1-b)
            expect(self.q("#asFeedback")).to_contain_text("修正")
            assert not self.q("#asNext a").count()
            self.count(n-1)
            self.shot(f"wrong-{n}","#asFeedback")
            if n==1:
                self.guide()
            self.pick(a,b)
            expect(self.q("#asFeedback")).to_contain_text("通过")
            self.count(n)
            self.sample(n)
            self.shot(f"step-{n}","#asFeedback")
            if n==1:
                self.export(1)
            if n<4:
                self.tap("#asNext a")
                self.step(n+1)
                if n==2:
                    self.go("assemble")
                    self.step(3)
                    self.count(2)
            print(f"PASS {self.width}px step {n} corrected, checked archived {MODES[n-1]}",flush=True)
        md=self.export(4)
        self.tap("#asSave")
        self.tap("#asSave")
        self.tap("#asNext a")
        expect(field).to_be_visible()
        assert field.input_value().rstrip()==original+"\n\n"+md
        self.go("assemble/3")
        self.step(3)
        self.page.reload()
        self.step(3)
        self.count(4)
        self.pick(0,1)
        self.count(4)
        assert self.export(4)==md
        assert self.page.evaluate("""()=>{
          const s=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
          return !Object.keys(s.ran||{}).length && !Object.keys(s.predict||{}).length && !s.done?.ram
        }""")
        print(f"PASS {self.width}px 9 components, 12 anchors, resume, export and week 5 append once",flush=True)

    def returns(self,db):
        self.go("weeks/5")
        field=self.q("#work")
        old=field.input_value()
        assert old.count("### 双口 RAM · UVM 组装记录")==1
        def from_week(route):
            self.tap(f'#main a[href="#/{route}/week-5"]')
            expect(self.q("#weekBack a")).to_have_attribute("href","#/weeks/5")
        def return_link(css):
            expect(self.q(css)).to_have_attribute("href","#/weeks/5")
            self.tap(css)
            expect(field).to_have_value(old)
        lessons=[e for c in db["chapters"] for e in c["lessons"]]
        for name,category,items in (("objects","lesson",lessons),("uvm-async","project",db["projects"])):
            quiz=next(e for e in items if e["id"]==name)["quiz"]
            n=quiz["answer"]
            from_week(category+"/"+name)
            return_link("#weekBack a")
            for correct in (False,True):
                from_week(category+"/"+name)
                answer=n if correct else (n+1)%len(quiz["options"])
                self.tap(f'#quiz [data-action="answer:{answer}"]')
                expect(self.q("#quiz .feedback."+("right" if correct else "bad"))).to_be_visible()
                if correct:
                    self.shot(category+"-back","#quiz .quizReturn")
                return_link("#quiz .quizReturn")
        predict=next(x["answer"] for x in db["exercises"] if x["id"]=="handle-copy")
        for pick in ((predict+1)%2,predict):
            from_week("practice/handle-copy")
            self.tap(f'#prediction [data-action="predict:{pick}"]')
            expect(self.q("#prediction .feedback")).to_be_visible()
            self.shot("prediction-back",".weekAgain a")
            return_link(".weekAgain a")
        from_week("assemble/1")
        self.step(1)
        self.tap('#assembly .asNav a[href="#/assemble/3/week-5"]')
        self.step(3)
        return_link("#weekBack a")
        assert self.page.evaluate("""()=>{
          const s=JSON.parse(localStorage.getItem('ic-academy.v1'))
          return s.predict['handle-copy'] && !Object.keys(s.ran||{}).length
        }""")
        print(f"PASS {self.width}px lesson, project, quiz, prediction and assembly return to week 5 draft",flush=True)

    def related(self,db,project):
        quiz=(next(x["quiz"] for x in db["projects"] if x["id"]=="ram") if project else
              next(x["quiz"] for c in db["chapters"] for x in c["lessons"] if x["id"]=="nba"))
        destination="project/ram" if project else "lesson/nba"
        if project:
            self.go("weeks/5")
        right=quiz["answer"]
        for tag,suffix in (("w","/week-5"),("d","/study-task.assemble-3"),("o","")):
            target="assemble/3"+suffix
            lesson=destination+"/from-assemble-3-"+tag
            if tag=="w":
                self.tap('#main a[href="#/assemble/1/week-5"]')
                self.step(1)
                self.tap(f'.asNav a[href="#/{target}"]')
            elif tag=="d":
                self.go("study/outline")
                topic=self.q("#studyOutline summary").nth(4)
                link=self.q(f'#main a[href="#/{target}"]').first
                if not link.is_visible():
                    (topic.tap if self.width<600 else topic.click)()
                (link.tap if self.width<600 else link.click)()
            else:
                self.go(target)
            self.step(3)
            for answer in (None,(right+1)%len(quiz["options"]),right):
                self.tap(f'#assembly a[href="#/{lesson}"]')
                expect(self.page).to_have_url(self.base+"#/"+lesson)
                if tag=="w" and answer is None:
                    self.page.reload()
                expect(self.q("#asBack a")).to_have_attribute("href","#/"+target)
                back="#asBack a"
                if answer is not None:
                    self.tap(f'#quiz [data-action="answer:{answer}"]')
                    expect(self.q("#quiz .feedback."+("right" if answer==right else "bad"))).to_be_visible()
                    back="#quiz .quizReturn"
                    expect(self.q(back)).to_have_attribute("href","#/"+target)
                    if answer==right:
                        self.shot("return-"+destination.split('/')[1]+"-"+tag,back)
                self.tap(back)
                self.step(3)
                expect(self.page).to_have_url(self.base+"#/"+target)
                self.count(4)
                if tag=="w":
                    expect(self.q("#weekBack a")).to_have_attribute("href","#/weeks/5")
                elif tag=="d":
                    expect(self.q("#assembly .nextrow>a")).to_have_attribute("href","#/study")
                else:
                    assert not self.q("#weekBack").count()
            print(f"PASS {self.width}px {destination} header, wrong and right answers return to {target}",flush=True)


def run(base,shots):
    with urlopen(base+"api/library",timeout=20) as req:
        db=json.load(req)
        data=db["assembly"]
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in HEIGHT:
            v=Walk(browser,base,width,shots,data,errors)
            try:
                v.complete()
                v.returns(db)
                for project in (False,True):
                    v.related(db,project)
            except Exception:
                v.shot("failure")
                raise
            finally:
                v.ctx.close()
        for name,key in [("source",data["sourceKey"])]+[(c["id"],c["key"]) for c in data["cases"]]:
            v=Walk(browser,base,320,shots,data,errors,key)
            try:
                v.go("assemble/1")
                v.q("#assembly[data-state=error]").wait_for()
                assert v.damaged and not v.q("#assembly button").count()
                expect(v.q("#assembly [role=alert]")).to_be_visible()
                if name=="source":
                    v.shot("bad-evidence")
                print("PASS rejected",name,flush=True)
            finally:
                v.ctx.close()
        browser.close()
    assert not errors,errors
    print("PASS assembly UI. No live simulation.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int)
    parser.add_argument("--shots",type=Path)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
