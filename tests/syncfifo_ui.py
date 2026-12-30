"""Synchronous FIFO timeline checks. Run from tests/ against a disposable CourseServer.
In the staging folder, run directly for an offline page or pass --live to
exercise the integrated project, its two lessons and debug activity.
"""
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "server.py").is_file())
LIVE = HERE.name == "tests" or "--live" in sys.argv
LAB = ROOT / "labs/syncfifo" if LIVE else HERE / "syncfifo"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE / "output/playwright"
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("syncfifo.log", "syncfifo.fault.log")]
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/syncfifo.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {syncfifoWidget} from './syncfifo.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'syncfifo',logKey:'normal',files:[{path:'logs/syncfifo.fault.log',key:'fault'}]}
window.restart=(override={})=>{a.innerHTML=syncfifoWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=syncfifoWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
  requestAnimationFrame(()=>{window.restart();release()})
}
window.restart()
</script></html>"""


def evidence(base):
    def read(f):
        return json.loads(f.read_text(encoding="utf8"))

    def get(path):
        with urlopen(base + path, timeout=12) as res:
            return json.load(res)

    ids = ["fifo-edge", "fifo-wrap"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "syncfifo"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/syncfifo.fault.log"]
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad]
        lessons = [r for c in data["chapters"] for r in c["lessons"] if r["id"] in ids]
        [case] = [r for r in data["faults"] if r["project"] == "syncfifo"]
        assert case["key"] == fault["key"]
    else:
        paths = ["/normal", "/fault"]
        lessons = read(HERE / "lessons.json")
        case = read(HERE / "debug.json")
    meta = read(LAB / "source.json")
    assert sorted(r["id"] for r in lessons) == ids
    for row in lessons:
        assert row["project"] == "syncfifo" and row["url"] == meta["repo"] + "/tree/" + meta["commit"]
    assert case["path"] == "labs/syncfifo/logs/syncfifo.fault.log" and case["answer"] == 2
    assert original[1][26:30] == case["lines"]
    assert original[0][163:165] == case["lines"][:2] and original[0][165] != case["lines"][2]
    return [base+path for path in paths], lessons, case


def corrupt_pairs():
    pairs = [(good,""), ("",bad), (bad,good), (bad,bad), (good,good)]
    for i, tests in enumerate((
        [("TRACE tick=1 ", "TRACE tick=2 "), ("rst_n=1 wr=1","rst_n=0 wr=1"),
         ("AFTER tick=2", "AFTER tick=2\nAFTER tick=2"), ("m0=xx","m0=00"),
         ("din=f6","din=23"), ("dout=b2","dout=b3"), ("count=4 full=1","count=4 full=0"),
         ("empty=1","empty=0"), ("wp=5 rp=2","wp=6 rp=2"), ("AFTER tick=14","AFTER tick=13"),
         ("m3=18","m3=29"), ("m0=29","m0=xx"), ("TIMELINE PASS","TIMELINE FAIL"),
         ("196000","197000"), ("PASS syncfifo |","FAIL syncfifo |")],
        [("910320179f77c9fd","0000000000000000"),("-DBUG_4 ",""),
         ("EXIT 0\n\n$ vvp","EXIT 1\n\n$ vvp"), ("$ vvp -N","$ vvp -B"),
         ("AFTER tick=9 count=4","AFTER tick=9 count=3"), ("wp=6 rp=2","wp=6 rp=3"),
         ("FATAL: timeline","AFTER tick=10\nFATAL: timeline"), ("FATAL: timeline",""),
         ("expected_data=c3","expected_data=b2"), ("106000","116000"), ("EXIT 1","EXIT 0"),
         ("DETECTED syncfifo |","PASS syncfifo |")]
    )):
        for old, new in tests:
            both=[good,bad]
            assert old in both[i]
            both[i]=both[i].replace(old,new,1)
            pairs.append(tuple(both))
    return pairs


# Collect all visible values with browser-native slider events and verify against raw rows in Python.
SAMPLE = """(root,t)=>{
  const slider=root.querySelector('#syncfifoRange')
  slider.value=t
  slider.dispatchEvent(new Event('input',{bubbles:true}))
  const texts=selector=>Array.from(root.querySelectorAll(selector),s=>s.textContent)
  return {
    t:root.dataset.tick, mode:root.dataset.mode,
    q: ['pre','post'].map(k=>texts('[data-sample='+k+'] strong')),
    slots:texts('[data-slot] strong'),
    valid:Array.from(root.querySelectorAll('[data-slot]'),e=>e.dataset.valid),
    bits:texts('.sfBits'),
    lines:texts('.sfRaw code'),
    halt:!root.querySelector('#syncfifoHalt').hidden
  }
}"""


def check_samples(samples, which):
    rows=original[which]
    start=rows.index("$ vvp -N timeline.vvp")+1
    assert len(samples)==(10 if which else 19)
    queue=[]
    for i,s in enumerate(samples):
        first=start+2*i
        before,after=rows[first:first+2]
        def parse(line):
            return dict(pair.split("=") for pair in line.split()[1:])
        a,b=parse(before),parse(after)
        assert s["t"]==str(i) and s["mode"]==("fault" if which else "normal")
        assert s["halt"]==(which==1 and i==9)
        assert s["q"][0]==queue+[a["dout"].upper()]
        cells=[b["m"+str(k)].upper() for k in range(4)]
        order=[(int(b["rp"])+j)%4 for j in range(int(b["count"]))]
        queue=[cells[k] for k in order]
        assert s["q"][1]==queue+[b["dout"].upper()]
        assert s["slots"]==cells
        assert s["valid"]==[str(k in order).lower() for k in range(4)]
        assert s["bits"]==[f"{int(b[name]):03b}" for name in ("rp","wp")]
        assert f"{first+1}　{before}" in s["lines"] and f"{first+2}　{after}" in s["lines"]
        if i>9:
            assert all("FATAL" not in line for line in s["lines"])
        elif i==9:
            assert "30　"+original[1][29] in s["lines"]


def run(base):
    (normal_url, fault_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "syncfifo.js": HERE/"syncfifo.js", "syncfifo.css": HERE/"syncfifo.css"}

    def guard(route):
        req = route.request
        path = req.url.split("/")[-1]
        if req.method != "GET" or not req.url.startswith(base + "/"):
            errors.append((req.method, req.url))
            route.abort()
        elif req.url in overrides:
            if LIVE:
                route.fulfill(json={"text": overrides[req.url]})
            else:
                route.fulfill(body=overrides[req.url], content_type="text/plain")
        elif LIVE:
            seen.add(req.url)
            route.continue_()
        elif req.url in paths:
            route.fulfill(body=paths[req.url], content_type="text/plain")
        elif path in files:
            route.fulfill(path=files[path], content_type="text/css" if path.endswith(".css") else "text/javascript")
        elif path == "":
            route.fulfill(body=PAGE, content_type="text/html")
        else:
            route.abort()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        pg = browser.new_page(viewport={"width": 1440, "height": 960})
        pg.set_default_timeout(8000)
        pg.route("**/*", guard)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("response", lambda r: errors.append((r.status,r.url)) if r.status >= 400 else None)
        q = pg.locator
        host = q("#syncfifoLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#syncfifoLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "1"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/syncfifo", state="ready"):
            url = base + "/" + ("#/" + path if LIVE else "")
            if pg.url == url:
                pg.reload()
            else:
                pg.goto(url)
            wait(path, state)

        def fit():
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            off = host.evaluate("""n=>Array.from(n.querySelectorAll('*')).filter(
              e=>e.clientWidth && e.scrollWidth > e.clientWidth + 2).map(
              e=>[e.className,e.tagName,e.scrollWidth,e.clientWidth])""")
            assert not off, off

        def grab(name):
            SHOTS.mkdir(exist_ok=True, parents=True)
            host.screenshot(path=str(SHOTS / ("syncfifo-" + name + ".png")))

        def tick(t,mode="normal"):
            assert host.get_attribute("data-tick")==str(t)
            assert host.get_attribute("data-mode")==mode

        for width in [1440,768,390,320]:
            pg.set_viewport_size({"width":width,"height":950})
            visit()
            fit()
            assert "A1" in q("#syncfifoAfter").text_content()
            q("#syncfifoPrev").click()
            tick(0)
            assert q("#syncfifoPrev").is_disabled()
            q("#syncfifoNext").click()
            tick(1)
            q("#syncfifoPredict").check()
            assert q("#syncfifoResult").is_hidden() and not q("#syncfifoAfter").text_content()
            assert q("#syncfifoPlay").is_disabled()
            assert not any("AFTER " in x for x in q(".sfRaw code").all_text_contents())
            fit()
            for t,answer in [(1,2),(6,1),(9,3),(17,0)]:
                q(f'[data-fifo-tick="{t}"]').click()
                tick(t)
                assert q("#syncfifoResult").is_hidden()
                q(f'[data-fifo-guess="{(answer+1)%4}"]').click()
                assert q("#syncfifoTip").text_content() and q("#syncfifoResult").is_hidden()
                q(f'[data-fifo-guess="{answer}"]').click()
                assert "答对" in q("#syncfifoTip").text_content()
                assert q("#syncfifoResult").is_visible()
            q("#syncfifoDiff").click()
            tick(9,"fault")
            assert q("#syncfifoResult").is_hidden()
            q("#syncfifoReveal").click()
            assert "读写都做" in q("#syncfifoTip").text_content()
            assert q("#syncfifoHalt").is_visible()
            q("#syncfifoPredict").uncheck()
            tick(9,"fault")
            assert q("#syncfifoNext").is_disabled() and q("#syncfifoPlay").is_disabled()
            assert q('[data-fifo-tick="11"]').is_disabled()
            assert q(".sfCompare strong").all_text_contents()==["D4 E5 F6","C3 D4 E5 F6"]
            fit()
            if width in (1440,390):
                grab("fault-"+str(width))
            check_samples([host.evaluate(SAMPLE,i) for i in range(10)],1)
            q("#syncfifoPrev").click()
            tick(8,"fault")
            if width==1440:
                q("#syncfifoPlay").click()
                q('#syncfifoLab[data-tick="9"]').wait_for()
                assert q("#syncfifoPlay").text_content()=="播放"
            else:
                q("#syncfifoNext").click()
            tick(9,"fault")
            q("#syncfifoNormal").click()
            tick(9)
            check_samples([host.evaluate(SAMPLE,i) for i in range(19)],0)
            assert q("#syncfifoNext").is_disabled()
            q('[data-fifo-tick="11"]').click()
            tick(11)
            assert "0 − 5" in q("#syncfifoExplain").text_content()
            assert q('[data-sample="post"] strong').all_text_contents()==["F6","07","18","E5"]
            q("#syncfifoRange").press("ArrowRight")
            tick(12)
            q('[data-fifo-tick="17"]').click()
            assert q('[data-slot="0"]').get_attribute('data-valid')=='false'
            assert '29' in q('[data-slot="0"]').text_content()
            if width==390:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("reset-dark")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q("#syncfifoFault").click()
            tick(9,"fault")
            q("#syncfifoLog summary").click()
            fit()
            if LIVE:
                for lesson in lessons:
                    visit("lesson/"+lesson["id"])
                    q("#syncfifoDiff").click()
                    tick(9,"fault")
                    fit()
                    answer=lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/syncfifo"]').click()
                    wait("project/syncfifo")
                q('a[href="#/debug/syncfifo"]').first.click()
                q('#main[data-route="debug/syncfifo"] .evidence').wait_for()
                assert not host.count() and q(".evidence code").all_text_contents()==case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip()==bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/syncfifo"]').click()
                wait("project/syncfifo")
            print(width,"PASS 19 normal + 10 fault samples and predictions", "integrated" if LIVE else "isolated",flush=True)

        if LIVE:
            assert {normal_url,fault_url,base+"/syncfifo.js",base+"/syncfifo.css"} <= seen
            stalled=[]
            pg.route(fault_url,lambda r:stalled.append(r),times=1)
            with pg.expect_request(fault_url):
                pg.goto(base+"/#/lesson/fifo-edge")
            q('#main[data-route="lesson/fifo-edge"] #syncfifoLab[data-state=loading]').wait_for()
            visit("lesson/fifo-wrap")
            [old]=stalled
            old.fulfill(json={"text":"stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/fifo-wrap")
        else:
            pg.evaluate("window.remount()")
            wait("project/syncfifo")
            pg.evaluate("window.restart({files:[]})")
            q("#syncfifoLab[data-state=error]").wait_for()
        overrides.update({normal_url:good.replace("\n","\r\n"),fault_url:bad.rstrip("\n")})
        visit()
        pairs=corrupt_pairs()
        for i,(a,b) in enumerate(pairs):
            overrides.update({normal_url:a,fault_url:b})
            try:
                visit("lesson/fifo-edge" if i%2 else "lesson/fifo-wrap","error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#syncfifoRange").count()==0 and q("#syncfifoLab [role=alert]").is_visible()
        print("Malformed, swapped or missing log pairs rejected:",len(pairs))
        overrides.clear()
        visit()
        assert not errors,errors
        browser.close()


def main():
    if not LIVE:
        return run("http://isolated.invalid")
    sys.path.insert(0, str(ROOT))
    import server

    class ReadOnly(server.App):
        def do_POST(self):
            self.reply({"error":"GET only in UI checks"},405)

        def log_message(self, fmt, *args):
            if len(args) > 1 and str(args[1]).startswith(("4","5")):
                super().log_message(fmt, *args)

    with tempfile.TemporaryDirectory(prefix="ic-syncfifo-ui-") as tmp:
        with server.make_server(0, Path(tmp)) as httpd:
            httpd.RequestHandlerClass = ReadOnly
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                run(f"http://127.0.0.1:{httpd.server_port}")
            finally:
                httpd.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
