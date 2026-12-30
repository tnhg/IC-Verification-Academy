"""FIR handoff exercise. Read-only localhost, new Chrome profiles, no simulator."""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

sys.dont_write_bytecode = True
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "server.py").is_file())
sys.path.insert(0, str(ROOT / "tests"))
from journey_ui import site

ROUTE = "lesson/job-fir-signoff"
FLOOR, RAILS = "logs/fir-floor.log", "logs/fir-rails.log"
DIV, CLIP = "controls/fir-floor.log", "controls/fir-rails.log"
# File, supplied interval, evidence, decision, and a tempting insufficient line.
CASES = [
    (DIV, 45, 52, 46, 1, 52),
    (RAILS, 66, 72, 68, 0, 67),
    (CLIP, 46, 50, 0, 2, 50),
    (FLOOR, 70, 77, 73, 0, 72),
    (RAILS, 66, 67, 0, 2, 67),
    (CLIP, 43, 50, 44, 1, 45),
]


def get(url):
    with urlopen(url, timeout=30) as resp:
        return json.load(resp)


def archives(base):
    db = get(base + "api/library")
    files = {}
    for item in db["exercises"]:
        if item["id"] not in ("fir-floor", "fir-rails"):
            continue
        for role, field in (("logs", "logKey"), ("controls", "controlKey")):
            path = f"{role}/{item['id']}.log"
            raw = (ROOT / "labs/exercises" / path).read_bytes()
            text = raw.decode("utf-8").replace("\r\n", "\n")
            url = base + "api/text/" + item[field]
            assert get(url)["text"].replace("\r\n", "\n") == text
            lines = text.splitlines()  # preserve a real blank final line
            assert text.endswith("\n") and len(lines) == {FLOOR: 77, RAILS: 72, DIV: 52, CLIP: 50}[path]
            assert sum(s.startswith("$ xsim ") for s in lines) == 1
            if role == "logs":
                assert sha256(raw).hexdigest() == item["logSha"]
                assert item["log"] == path and lines.count(item["result"]) == 1
                assert not any(s.startswith("Fatal:") for s in lines)
                assert lines[-1] == "" and "Exiting xsim" in lines[-2]
                assert lines[-4].startswith("$finish called at time")
            else:
                assert lines[-1] == "EXIT 0" and lines.count("EXIT 0") == 3
                assert not any(s.startswith("RESULT ") for s in lines)
                assert sum(s.startswith("Fatal:") for s in lines) == 1
            files[path] = (url, text, lines)
    assert len({r[0] for r in files.values()}) == 4
    assert "SWEEP weights=524281" in files[FLOOR][2][71]
    assert "misses=229376" in files[FLOOR][2][72]
    assert "SWEEP sent=262144 received=262144 dc=65536" in files[RAILS][2][66]
    assert "wrong=32768" in files[RAILS][2][67]
    for path, n, error, ns in ((DIV,46,"Wrong conversion w=-262143",2), (CLIP,44,"Gain path v=-32768",65)):
        lines = files[path][2]
        assert lines[n-1] == "Fatal: " + error and lines[n].startswith(f"Time: {ns} ns ")
    for path, first, last, want, _, _ in CASES:
        # A selected result/fatal must actually be present in the supplied excerpt.
        marks = [n for n in range(first,last+1) if files[path][2][n-1].startswith(("RESULT ", "Fatal:"))]
        assert marks == ([want] if want else [])
    print("PASS archived inputs | four GET texts match disk | two complete sweeps and two expected Fatals", flush=True)
    return files


class Reader:
    def __init__(self, browser, base, files, width, shots):
        self.width, self.base, self.files, self.shots = width, base, files, shots
        self.mobile = width < 600
        self.ctx = browser.new_context(viewport={"width":width,"height":{320:640,390:790,1440:760}[width]},
                                       is_mobile=self.mobile, has_touch=self.mobile, locale="zh-CN")
        self.errors = []
        self.ctx.route("**/*", self.only_local)
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda err:self.errors.append(str(err)))
        self.p.set_default_timeout(10000)
        self.q = self.p.locator
        self.box = self.q("#firReview")

    def only_local(self, route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(self.base):
            self.errors.append(req.method + " " + req.url)
            return route.abort()
        route.continue_()

    def tap(self, target):
        el = self.q(target).first
        (el.tap if self.mobile else el.click)()

    def load(self, error=False):
        expect(self.q(f'#main[data-route="{ROUTE}"] #firReview')).to_have_count(1)
        expect(self.box).to_have_attribute("data-state", "error" if error else "ready")
        if not error:
            expect(self.box).to_have_attribute("data-item","0")
            expect(self.box).to_have_attribute("data-result","open")
            expect(self.q("#frCount")).to_contain_text("0 / 6")
            expect(self.q("[data-fr-tab]")).to_have_count(6)
            expect(self.q("#frProof")).to_be_hidden()

    def progress(self):
        state = self.p.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1') || '{}')")
        # A reload expands empty RAM answers to pairs of nulls. Neither shape
        # carries a selection. Keep actual RAM answers and all graded state.
        ram = state.get("assembly", {}).get("answers", {})
        for key in list(ram):
            if ram[key] == [None,None]:
                del ram[key]
        # Reading, theme and bookmarks can change without submitting any answers.
        return {k:v for k,v in state.items() if k not in ("reader", "last", "dark")}

    def fit(self):
        assert self.p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        clipped = self.box.evaluate("""root=>[...root.querySelectorAll('*')].filter(
           n=>n.clientWidth>1 && n.scrollWidth>n.clientWidth+2
           && !['scroll','auto'].includes(getComputedStyle(n).overflowX))
           .map(n=>[n.id,n.tagName,n.scrollWidth,n.clientWidth])""")
        assert not clipped, (self.width, clipped)
        assert not self.errors, self.errors

    def shot(self, name):
        if self.shots:
            self.box.screenshot(path=self.shots/f"fir-review-{self.width}-{name}.png", animations="disabled")

    def count(self, n):
        expect(self.q("#frCount")).to_contain_text(f"{n} / 6")
        assert sum("✓" in s for s in self.q("[data-fr-tab]").all_inner_texts()) == n

    def check_one(self, i, case):
        path, first, last, pin, verdict, distractor = case
        lines = self.files[path][2]
        self.count(i)
        expect(self.box).to_have_attribute("data-item",str(i))
        expect(self.q(f'[data-fr-tab="{i}"]')).to_have_attribute("aria-pressed","true")
        assert self.q("[data-fr-line][aria-pressed=true]").count() == 0
        expect(self.box).to_contain_text(path)
        expect(self.box).to_contain_text(f"{first}–{last}")
        supplied = self.q(".frLines [data-fr-line]").evaluate_all("""nodes=>nodes.map(el=>[
          Number(el.dataset.frLine),el.querySelector('b').textContent,el.querySelector('code').textContent])""")
        assert supplied == [[n,str(n),lines[n-1]] for n in range(first,last+1) if lines[n-1]], (i,supplied)
        assert self.q("[data-fr-verdict]").all_inner_texts() == ["基线通过","指定故障被检出","证据不足"]
        self.fit()
        if i in (0,2,4):
            self.shot(f"item{i+1}-open")
        line = lambda n: f'[data-fr-line="{n}"]'
        pick = lambda choice: f'[data-fr-verdict="{choice}"]'

        def retry(why):
            expect(self.box).to_have_attribute("data-result","retry")
            expect(self.q("#frFeedback")).to_contain_text(why)
            expect(self.q("#frProof")).to_be_hidden()
            self.count(i)

        self.tap(pick(verdict))
        retry("先选择")
        self.tap(line(distractor))
        self.tap(pick(verdict))
        retry("再找一次")
        self.tap(line(pin))
        expect(self.box).to_have_attribute("data-result","open")
        expect(self.q(line(pin))).to_have_attribute("aria-pressed","true")
        expect(self.q("[data-fr-line][aria-pressed=true]")).to_have_count(1)
        for wrong in sorted({0,1,2}-{verdict}):
            self.tap(pick(wrong))
            retry("依据选对了")
        if self.mobile:
            self.tap(pick(verdict))
        else:
            self.q(pick(verdict)).press("Enter")
        expect(self.box).to_have_attribute("data-result","correct")
        expect(self.q("#frFeedback")).to_contain_text("判断正确")
        tip = ["2 ns","262144","44","misses","RESULT","65 ns"][i]
        expect(self.q("#frFeedback")).to_contain_text(tip)
        self.count(i+1)
        expect(self.q("#frProof")).to_be_visible()
        expect(self.q("#frProof pre")).to_be_hidden()
        self.tap(pick(verdict))  # repeated sign-off is not another handoff
        self.count(i+1)
        self.tap("#frProof summary")
        raw = self.q("#frProof pre")
        expect(raw).to_be_visible()
        assert raw.text_content() == "\n".join(f"{n}  {s}" for n,s in enumerate(lines,1)), (i,path)
        at=pin or (44 if path==CLIP else 68)
        assert self.q('#frHighlight').text_content()==f"{at}  {lines[at-1]}"
        self.p.wait_for_function("""()=>{const a=document.querySelector('#frProof pre').getBoundingClientRect(),
          b=document.querySelector('#frHighlight').getBoundingClientRect();return b.top>=a.top-1&&b.bottom<=a.bottom+1}""",timeout=3000)
        raw.evaluate("e=>e.scrollTop=e.scrollHeight")
        assert raw.evaluate("e=>Math.abs(e.scrollHeight-e.clientHeight-e.scrollTop)<2")
        self.fit()
        if i in (0,1,2,5):
            self.shot(f"item{i+1}-proof")
        if i==0:
            self.tap(line(distractor))
            expect(self.q("#frProof")).to_be_hidden()
            self.tap(line(pin))
            self.tap(pick(verdict))
            self.count(1)
        self.tap("#frNext")
        expect(self.box).to_have_attribute("data-item",str((i+1)%6))
        expect(self.q("#frProof")).to_be_hidden()

    def study(self):
        self.p.goto(self.base+"#/project/fir4")
        self.q("#fir4Lab[data-state=ready]").wait_for()
        if self.width == 390:
            self.tap("#header [data-action=theme]")
            assert self.q("html").evaluate("n=>n.classList.contains('dark')")
        self.tap(f'#main a[href="#/{ROUTE}"]:visible')
        self.load()
        start = self.progress()
        assert not any(start.get(k) for k in ("done","wrong","ran","predict","judged","works","checks"))
        for i,case in enumerate(CASES):
            self.check_one(i,case)
        self.count(6)
        self.shot("complete")
        assert self.progress()==start, "local-only review wrote progress"
        self.tap('[data-fr-tab="5"]')
        self.count(6)
        expect(self.box).to_have_attribute("data-item","5")
        self.p.reload()
        self.load()
        assert self.progress()==start, "reload converted local review to progress"
        for name in ("floor", "rails"):
            self.tap(f'#main a[href="#/lesson/sv-fir-{name}"]:visible')
            expect(self.q("#firFixedLab")).to_have_attribute("data-state","ready")
            self.p.go_back()
            self.load()
        self.fit()
        print(f"PASS {self.width} | six excerpts, no-line, false line, wrong decisions, correct pin, full archives, no grading, two return links",flush=True)

    def tamper(self):
        # Touch one input at a time. Send only browser-local replacements, never write the archive.
        for path,(url,raw,lines) in self.files.items():
            other = ({"logs":"controls","controls":"logs"}[path.split("/")[0]] + "/" + path.split("/")[1])
            for kind, body in (("missing", None), ("empty",""), ("truncated","\n".join(lines[:-5])+"\n"),
                               ("swapped",self.files[other][1]), ("header changed","!"+raw[1:])):
                assert body != raw
                seen = []
                def intercept(route):
                    seen.append(route.request.url)
                    assert route.request.method=="GET"
                    if body is None:
                        return route.fulfill(status=404,json={"error":"missing"})
                    route.fulfill(json={"text":body})
                self.p.goto(self.base+"#/home")
                self.q('#main[data-route="home"]').wait_for()
                self.p.route(url,intercept)
                try:
                    self.p.goto(self.base+"#/"+ROUTE)
                    self.load(error=True)
                    assert seen==[url], (path,kind,seen)
                    expect(self.box.get_by_role("alert")).to_be_visible()
                    assert self.box.locator("button, pre, #frProof, #frCount").count()==0
                    self.fit()
                    if kind=="swapped" and path==CLIP:
                        self.shot("rejected")
                finally:
                    self.p.unroute(url,intercept)
            self.p.goto(self.base+"#/home")
            self.q('#main[data-route="home"]').wait_for()
            self.p.goto(self.base+"#/"+ROUTE)
            self.load()
            print("PASS rejection and recovery |", path, "| HTTP 404, empty, truncated, swapped, edited first line",flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int)
    ap.add_argument("--shots", type=Path)
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    with (nullcontext(f"http://127.0.0.1:{args.port}/") if args.port else site()) as base, sync_playwright() as pw:
        files = archives(base)
        with pw.chromium.launch(channel="chrome") as browser:
            for width in (320,390,1440):
                r = Reader(browser,base,files,width,args.shots)
                try:
                    r.study()
                    if width==1440:
                        r.tamper()
                    assert not r.errors,r.errors
                finally:
                    r.ctx.close()
    print("PASS FIR review | GET only | three fresh profiles | 20 invalid inputs | zero simulations")


if __name__=="__main__":
    main()
