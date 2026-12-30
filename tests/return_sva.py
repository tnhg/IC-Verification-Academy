"""SVA practice. Exercise feedback, overlapping obligations and task origins without running RTL.

Use python tests/return_sva.py [--shots DIR] [--port PORT]. Default is an isolated service.
"""
import argparse
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
ALLOWED = {"/api/properties/preview", "/api/properties/archive"}
SIZES = {320:640, 390:790, 1440:650}


@contextmanager
def site(port):
    if port is not None:
        yield f"http://127.0.0.1:{port}"
        return
    import server

    class Offline(server.App):
        def do_POST(self):
            if self.path not in ALLOWED:
                return self.reject_post(405)
            return super().do_POST()

        def log_message(self, *args):
            pass

    with tempfile.TemporaryDirectory(prefix="ic-sva-ui-") as d, server.make_server(0,Path(d)) as srv:
        srv.RequestHandlerClass = Offline
        worker = threading.Thread(target=srv.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{srv.server_port}"
            assert not srv.batches.history()
        finally:
            srv.shutdown()
            worker.join(5)


class Lesson:
    def __init__(self, browser, base, width, shots, errors):
        self.width, self.base, self.shots, self.errors = width,base,shots,errors
        mobile = width < 600
        self.ctx = browser.new_context(viewport={"width":width,"height":SIZES[width]},
            locale="zh-CN",timezone_id="Asia/Shanghai",is_mobile=mobile,has_touch=mobile)
        self.p = self.ctx.new_page()
        self.p.set_default_timeout(6500)
        self.p.route("**/*",self.guard)
        self.p.on("pageerror",lambda e:errors.append(f"{width}px page error {e}"))
        self.q = self.p.locator

    def guard(self, route):
        r = route.request
        if r.url.startswith(self.base+"/") and (r.method == "GET" or
                r.method == "POST" and r.url[len(self.base):] in ALLOWED):
            return route.continue_()
        self.errors.append(f"Unexpected {r.method} {r.url}")
        route.abort()

    def verify(self, good, msg):
        line = f"{self.width}px {msg}"
        print("PASS" if good else "FAIL",line,flush=True)
        if not good:
            self.errors.append(line)

    def capture(self, name, selector=None):
        if self.shots:
            if selector:
                self.q(selector).first.evaluate("e=>e.scrollIntoView({block:'center'})")
            self.shots.mkdir(parents=True, exist_ok=True)
            self.p.screenshot(path=self.shots/f"{self.width}-{name}.png",animations="disabled")

    def tap(self, target):
        item = self.q(target).first if isinstance(target,str) else target
        (item.tap if self.width < 600 else item.click)()

    def arrive(self, route):
        self.q(f'#main[data-route="{route}"]').wait_for()
        if route.startswith("properties/"):
            self.q("#prReport").wait_for()
        assert self.p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), route

    def go(self, route):
        self.p.goto(self.base+"/#/"+route)
        self.arrive(route)

    def open(self, route):
        self.tap(f'#main a[href^="#/{route}"]:visible')
        self.arrive(route)

    def status(self, name):
        return self.p.evaluate("""id=>{
          const st=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
          return [!!st.predict?.[id], !!st.wrong?.[id]]
        }""",name)

    def feedback(self):
        for name,beat in (("same-cycle",4),("next-cycle",7),("backpressure",4),("reset-guard",8)):
            self.go("assertions/"+name)
            swap = '[data-action="benchSwap"]'
            checks=[]
            for n, good in ((1,False),(beat,True)):
                self.tap(f'[data-action="benchTick:{n}"]')
                msg = self.q("#resolution")
                expect(msg).to_contain_text("判断正确" if good else "再试一次")
                old = msg.inner_text()
                assert self.status(name)==[good,not good]
                self.tap(swap)
                expect(self.q("#benchWork")).to_contain_text("正常采样值")
                normal = msg.inner_text()
                fix = "data=42" if name=="backpressure" else "ack=1"
                checks.append(old != normal and "正常" in normal and "再试一次" not in normal
                              and fix in normal and f"第 {beat} 拍" in normal)
                assert self.status(name)==[good,not good]
                if good or name=="reset-guard":
                    self.capture(name+("-correct" if good else "-wrong"),".tickScroll")
                self.tap(swap)
                assert msg.inner_text()==old, (name,"feedback was not restored",old,msg.inner_text())
                assert self.status(name)==[good,not good]
            self.verify(all(checks),f"{name} normal feedback after wrong/right {checks} | {' '.join(normal.split())[:88]}")

    def overlap(self):
        self.go("properties/keep-word")
        self.tap("#prHint")
        self.tap(".prRef summary")
        self.tap("#prRead")
        self.q('#prReport[data-mode="reference"][data-state="exact"]').wait_for()
        self.tap("#prPending")
        sample = self.q("#prSample")
        expect(sample).to_have_attribute("data-tick","4")
        expect(sample).to_contain_text("第 5 拍")
        self.capture("tick4",".prTrack")
        for n,labels in ((2,("触发",)), (3,("通过","触发")), (4,("违例","待定"))):
            mark = self.q(f'[data-pr-tick="{n}"]')
            title = " ".join(mark.inner_text().split())
            lines = mark.locator("small").all_inner_texts()
            self.verify(len(lines)==2 and lines[-len(labels):]==list(labels),f"tick {n} expected {'+'.join(labels)} | {title}")
            self.tap(mark)
            expect(sample).to_have_attribute("data-tick",str(n))
            if n==3:
                expect(sample).to_contain_text("2 → 3")
                expect(sample).to_contain_text("第 4 拍")
                self.capture("tick3",".prTrack")
        self.tap("#prProof summary")
        expect(self.q("#prProof pre")).to_contain_text("Started: 45 ns")
        expect(self.q("#prProof pre")).to_contain_text("Time: 55 ns")
        assert not self.status("keep-word")[0]

    def origins(self):
        self.go("lesson/sva")
        self.open("properties/keep-word")
        self.verify(self.p.url.endswith("/properties/keep-word/from-lesson-sva"),"origin in property URL | "+self.p.url.split("#")[-1])
        self.capture("from-sva","#propertyLab a[href^='#/lesson/']")
        back = self.q('#main a[href="#/lesson/sva"]:visible')
        known = self.q('#main a[href^="#/lesson/"]').evaluate_all("es=>es.map(e=>[e.innerText,e.hash])")
        self.verify(bool(back.count()),f"return to SVA lesson 8 | {known}")
        if back.count():
            self.open("assertions/backpressure")
            assert self.p.url.endswith("/from-properties-keep-word/from-lesson-sva")
            self.p.reload()
            self.arrive("assertions/backpressure")
            self.tap('[data-action="benchTick:4"]')
            self.tap('#resolution a[href="#/properties/keep-word/from-lesson-sva"]')
            self.arrive("properties/keep-word")
            self.tap(back.first)
            self.arrive("lesson/sva")
        self.go("properties/idle-count")
        draft = "!(sv && sr) |=> $stable(samples)"
        self.q("#prCode").fill(draft)
        self.open("assertions/backpressure")
        self.verify(self.p.url.endswith("/assertions/backpressure/from-properties-idle-count"),"origin in chart URL | "+self.p.url.split("#")[-1])
        self.tap('[data-action="benchTick:4"]')
        expect(self.q("#resolution")).to_contain_text("判断正确")
        self.capture("from-idle-count","#resolution")
        source = self.q('#main a[href^="#/properties/idle-count"]:visible')
        labels = source.all_inner_texts()
        back = [source.nth(i) for i,t in enumerate(labels) if "回" in t or "继续" in t]
        self.verify(bool(back),f"return from chart to property 4 | {labels}")
        if back:
            self.tap('#resolution a[href="#/properties/idle-count"]')
            self.arrive("properties/idle-count")
            expect(self.q("#prCode")).to_have_value(draft)
            assert not self.status("idle-count")[0]

    def primary(self):
        self.go("lesson/sva-hold")
        self.open("properties/keep-word")
        assert self.p.url.endswith("/properties/keep-word")
        self.open("assertions/backpressure")
        assert self.p.url.endswith("/from-properties-keep-word")
        self.tap('.nextrow a.primary[href="#/properties/keep-word"]')
        self.arrive("properties/keep-word")
        back=self.q('#propertyLab a[href="#/lesson/sva-hold"]')
        expect(back).to_have_text("回到本课")
        self.tap(back)
        self.arrive("lesson/sva-hold")
        self.verify(True,"primary lesson retains canonical URL and return link")

    def portfolio(self):
        root="core/10/1"
        lesson="lesson/sva/core-10-1"
        prop="properties/keep-word/from-lesson-sva/core-10-1"
        chart="assertions/backpressure/from-properties-keep-word/from-lesson-sva/core-10-1"
        self.p.goto(self.base+"/#/"+root)
        self.arrive("core/10")
        step=self.q('#coToday[data-co="9.0"]')
        step.wait_for()
        self.tap(f'#main a[href="#/{lesson}"]')
        self.arrive("lesson/sva")
        home=self.q(f'#main a[href="#/{root}"]:visible').first
        expect(home).to_be_visible()
        self.capture("portfolio-start")
        self.open("properties/keep-word")
        assert self.p.url.endswith("/"+prop), self.p.url
        draft="valid && !ready |=> valid && $stable(src) && $stable(data)"
        self.q("#prCode").fill(draft)
        self.open("assertions/backpressure")
        assert self.p.url.endswith("/"+chart), self.p.url
        self.p.reload()
        self.arrive("assertions/backpressure")
        self.tap('[data-action="benchTick:4"]')
        self.tap('[data-action="benchSwap"]')
        expect(self.q("#resolution")).to_contain_text("data=42")
        self.capture("portfolio-chart","#resolution")
        self.tap(f'#resolution a[href="#/{prop}"]')
        self.arrive("properties/keep-word")
        expect(self.q("#prCode")).to_have_value(draft)
        self.tap(f'#main a[href="#/{lesson}"]')
        self.arrive("lesson/sva")
        expect(home).to_be_visible()
        self.capture("portfolio-return")
        self.tap(home)
        self.arrive("core/10")
        expect(step).to_be_visible()
        assert self.p.url.endswith("/"+root)
        assert not self.status("keep-word")[0]
        self.verify(True,"portfolio 10/1 to lesson, property, chart reload and back to the same step")


def run(base, shots):
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in SIZES:
            page=Lesson(browser,base,width,shots,errors)
            try:
                for method in (page.feedback,page.overlap,page.origins,page.primary,page.portfolio):
                    try:
                        method()
                    except Exception as e:
                        page.capture("error-"+method.__name__)
                        page.verify(False,method.__name__+" "+type(e).__name__+" "+str(e)[:340])
            finally:
                page.ctx.close()
        browser.close()
    if errors:
        raise AssertionError(f"{len(errors)} SVA UI checks failed. See FAIL lines above.")
    print("PASS SVA feedback, overlapping obligations and both task origins without simulation")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int)
    parser.add_argument("--shots",type=Path)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
