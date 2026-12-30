"""First visit, accidental detours, portfolio and read-only daily-plan regressions.

Run python tests/onboarding.py. Use --port 38180 to reuse a local site or
--shots DIR to retain viewport screenshots. Only private browser profiles are used.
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

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.dont_write_bytecode = True
VIEWPORTS = {320:640,390:790,1440:650}
EDGE = "#/lesson/edge"
STUDY = "#/study"


@contextmanager
def local_site(port):
    if port is not None:
        yield f"http://127.0.0.1:{port}/"
        return
    sys.path.insert(0,str(ROOT))
    import server

    class ReadOnly(server.App):
        def do_POST(self):
            self.reply({"error":"Read-only browser test"},405)

        def log_message(self, fmt, *args):
            if len(args)>1 and str(args[1]).startswith(("4","5")):
                super().log_message(fmt,*args)

    with tempfile.TemporaryDirectory(prefix="ic-first-") as folder:
        with server.make_server(0,Path(folder)) as service:
            service.RequestHandlerClass = ReadOnly
            worker = threading.Thread(target=service.serve_forever, daemon=True)
            worker.start()
            try:
                yield f"http://127.0.0.1:{service.server_port}/"
                assert not service.batches.history()
            finally:
                service.shutdown()
                worker.join(5)


class Learner:
    def __init__(self, browser, base, width, shots, errors):
        self.base, self.width, self.shots, self.errors = base,width,shots,errors
        mobile = width < 800
        self.context = browser.new_context(viewport={"width":width,"height":VIEWPORTS[width]},
            has_touch=mobile,is_mobile=mobile,locale="zh-CN",timezone_id="Asia/Shanghai")
        self.p = self.context.new_page()
        # A weekday in this private profile, independent of CI timezone and weekend runs.
        self.p.clock.set_fixed_time("2026-12-30T09:00:00+08:00")
        self.p.set_default_timeout(7000)
        self.p.on("pageerror",lambda e:errors.append(f"{width} page error {e}"))
        def restrict(route):
            r = route.request
            if r.method != "GET" or not r.url.startswith(self.base):
                errors.append(f"{width} unexpected {r.method} {r.url}")
                route.abort()
            else:
                route.continue_()
        self.p.route("**/*",restrict)
        self.q = self.p.locator
        self.p.goto(base)
        self.arrive("home")

    def arrive(self, path):
        self.q(f'#main[data-route="{path}"]').wait_for()
        self.p.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
        assert self.p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (path,self.width)

    def tap(self, target):
        el = self.q(target).first if isinstance(target,str) else target
        (el.tap if self.width < 800 else el.click)()

    def named(self, name):
        self.tap(self.p.get_by_role("button",name=name,exact=True))

    def capture(self, name):
        if self.shots:
            self.shots.mkdir(parents=True,exist_ok=True)
            self.p.screenshot(path=str(self.shots/f"{self.width}-{name}.png"))

    def test(self, ok, case, details):
        msg = f"{self.width}px {case} | {details}"
        print("PASS" if ok else "FAIL",msg,flush=True)
        if not ok:
            self.errors.append(msg)

    def hero(self):
        primary = self.q("#main .hero a.primary").first
        expect(primary).to_be_visible()
        return primary.get_attribute("href")

    def home(self):
        if self.width < 800:
            self.tap('#header [data-action="menu"]')
        self.tap('#side a[href="#/home"]')
        self.arrive("home")

    def open_path(self, route):
        link = self.q(f'#main a[href="#/{route}"]:visible')
        if link.count():
            self.tap(link.first)
        else:
            self.p.goto(self.base+"#/"+route)
        self.arrive("/".join(route.split("/")[:2]))

    def quiz(self, n):
        self.tap(f'#quiz [data-action="answer:{n}"]')
        expect(self.q("#quiz .feedback.right")).to_be_visible()

    def return_to(self, origin, label):
        links = self.q('#quiz .feedback.right a[href], #quiz ~ .nextrow a[href], .nextrow a[href]').evaluate_all(
            "es=>es.filter(e=>e.getClientRects().length).map(e=>e.hash)")
        self.test(bool(links) and links[0] == origin, label, f"first post-quiz link should be {origin}, found {links}")
        # Continue testing the rest of the flow even if the call to action is missing.
        if origin in links:
            self.tap(f'#quiz .feedback a[href="{origin}"], .nextrow a[href="{origin}"]')
        else:
            self.tap(f'#main a[href="{origin}"]')
        self.arrive("/".join(origin[2:].split("/")[:2]))

    def entry(self):
        self.capture("home")
        start = self.hero()
        self.test(start.startswith(EDGE),"first visit starts with the edge lesson", start)
        self.tap("#main .hero a.primary")
        self.arrive("lesson/edge")
        self.home()
        self.open_path("path/1")
        self.capture("chapter")
        first = self.q(f'#main a[href="{EDGE}"]').first
        advanced = self.q('#main a[href="#/lesson/sv-funnel"]:visible')
        top = lambda locator: round(locator.evaluate("e=>e.getBoundingClientRect().top"))
        beginner_y = top(first)
        advanced_y = top(advanced.first) if advanced.count() else None
        self.test(beginner_y < VIEWPORTS[self.width] and (advanced_y is None or beginner_y < advanced_y),
            "chapter 1 opens before advanced coverage",f"edge y={beginner_y}, advanced y={advanced_y}")
        if advanced.count():
            self.tap(advanced.first)
            self.arrive("lesson/sv-funnel")
            self.p.go_back()
            self.arrive("path/1")
            self.home()
            self.capture("after-detour")
            dest = self.hero()
            self.test(dest.startswith(EDGE),"unanswered detour retains beginner entry",dest)

    def portfolio(self, answer):
        self.open_path("core")
        self.tap('#main a[href="#/core/1/1"]')
        self.arrive("core/1")
        self.tap(f'#main a[href^="{EDGE}"]')
        self.arrive("lesson/edge")
        self.tap('[data-action="edgeFlip:2"]')
        self.quiz(answer)
        self.capture("portfolio-quiz")
        self.return_to("#/core/1/1","return to portfolio 1, step 1")
        expect(self.q("#coToday")).to_have_attribute("data-co","0.0")

    def read_only(self, minutes, answer, traffic_answer):
        self.open_path("study")
        self.named(f"{minutes} 分钟")
        self.named("读源码与实测日志")
        self.named("启用计划")
        self.q(f'#main a[href^="{EDGE}/study-"]').first.wait_for()
        self.capture(f"plan-{minutes}")
        self.tap(f'#main a[href^="{EDGE}/study-"]')
        self.arrive("lesson/edge")
        self.tap('[data-action="edgeFlip:2"]')
        self.quiz(answer)
        self.capture(f"plan-{minutes}-quiz")
        self.return_to(STUDY,f"read-only {minutes} min returns to daily plan")
        if minutes == 30:
            self.tap('#main a[href^="#/first"]')
            self.arrive("first")
            for kind, value in (("ns",100),("ew",100),("next",None),("obs",7),("next",None),
                                ("toggle",1),("toggle",2),("next",None)):
                suffix = f'[data-value="{value}"]' if value is not None else ""
                self.tap(f'[data-fc="{kind}"]'+suffix)
            self.q('[data-fc="export"]').wait_for()
            self.tap('#main a[href^="#/project/traffic/quiz"]')
            self.arrive("project/traffic")
            self.quiz(traffic_answer)
            self.open_path("study")
        expect(self.q("#main")).to_contain_text("待做 0 分钟")
        expect(self.q("#main")).to_contain_text("读源码与实测日志")
        self.capture(f"day-{minutes}-done")
        self.home()
        self.capture(f"day-{minutes}-home")
        primary = self.hero()
        self.test(primary==STUDY,f"completed read-only {minutes} min goes to plan",primary)
        if primary == STUDY:
            self.tap("#main .hero a.primary")
            self.arrive("study")
            expect(self.q("#main")).to_contain_text("待做 0 分钟")
        assert self.p.evaluate("""()=>{
          const d=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
          return !!d.done.edge && Object.keys(d.ran||{}).length===0
        }""")


def run(base, shots):
    with urlopen(base+"api/library",timeout=20) as response:
        data = json.load(response)
    answer = next(x for c in data["chapters"] for x in c["lessons"] if x["id"]=="edge")["quiz"]["answer"]
    traffic = next(x for x in data["projects"] if x["id"]=="traffic")["quiz"]["answer"]
    errors = []
    jobs = [(w,"entry",()) for w in VIEWPORTS] + [(w,"portfolio",(answer,)) for w in (320,390)]
    jobs += [(w,"read_only",(n,answer,traffic)) for w in (320,390) for n in (15,30)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for w, name, args in jobs:
            learner = Learner(browser, base, w, shots, errors)
            try:
                getattr(learner,name)(*args)
            except Exception as exc:
                msg = f"{w}px {name} {args}: {type(exc).__name__} {str(exc)[:500]}"
                print("ERROR",msg,flush=True)
                errors.append(msg)
                learner.capture("error-"+name+"-"+str(args[:1]))
            finally:
                learner.context.close()
        browser.close()
    if errors:
        raise AssertionError(f"{len(errors)} onboarding failures. See the failed cases above.")
    print("PASS fresh mobile and desktop, task origins and daily plan completion without simulations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int)
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    with local_site(args.port) as base:
        run(base, args.shots)


if __name__ == "__main__":
    main()
