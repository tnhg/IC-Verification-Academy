"""RLE timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/rle" if LIVE else HERE.parent / "round10-project/rle"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("rle.log", "rle.fault.log")]
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/rle.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {rleWidget} from './rle.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'rle',logKey:'normal',files:[{path:'logs/rle.fault.log',key:'fault'}]}
window.restart=(override={})=>{a.innerHTML=rleWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=rleWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["rle-count", "rle-last"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "rle"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/rle.fault.log"]
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad]
        chapters = data["chapters"]
        lessons = [r for c in chapters for r in c["lessons"] if r["id"] in ids]
        [case] = [d for d in data["faults"] if d["project"] == "rle"]
        assert fault["key"] == case["key"]
        assert case.keys() == data["faults"][0].keys()
    else:
        paths = ["/normal", "/fault"]
        chapters = read(ROOT / "content/lessons.json")
        lessons = read(HERE / "lessons.json")
        [case] = read(HERE / "debug.json")
        assert case.keys() == read(ROOT / "content/debug.json")[0].keys()
    source = read(LAB / "source.json")
    assert [r["id"] for r in lessons] == ids
    for row, chapter in zip(lessons, (chapters[0], chapters[2])):
        if LIVE:
            assert row in chapter["lessons"]
        example = next(r for r in chapter["lessons"] if r.get("project") == "apbtimer")
        assert row.keys() == example.keys() and row["project"] == "rle"
        assert row["quiz"].keys() == example["quiz"].keys()
        assert all(b.keys() == example["body"][0].keys() for b in row["body"])
        assert row["url"] == source["repo"] + "/tree/" + source["commit"]
    assert case["path"] == "labs/rle/logs/rle.fault.log"
    excerpts = [s[s.index("sl="):] for s in original[1] if re.match(r"TRACE tick=25[4-7] ", s)]
    assert excerpts == case["lines"] and len(excerpts) == 4
    normal = [s[s.index("sl="):] for s in original[0] if re.match(r"TRACE tick=25[4-7] ", s)]
    assert next(i for i, p in enumerate(zip(excerpts, normal)) if p[0] != p[1]) == case["answer"] == 3
    for f, anchors in {
        "timeline.sv": {34: "pending &&", 36: "paused &&", 38: "if (m_valid)",
                        43: "EARLY_LAST", 52: "@(posedge clk)", 61: "decoded != accepted", 64: "$finish"},
        "vendor/rle/rtl/trace_rle32.sv": {4: "[31:0]", 9: "[7:0]", 22: "8'hff", 23: "s_ready",
                                         40: "s_valid && !s_ready", 48: "s_last", 49: "run_last <= 1"},
        "vendor/rle/tb/tb_trace_rle32.sv": {10: "m_valid && m_ready", 12: "m_count!==3",
                                            13: "m_count!==2", 14: "m_count!==1"}
    }.items():
        lines = (LAB / f).read_text(encoding="utf8").splitlines()
        for n, text in anchors.items():
            assert text in lines[n-1], (f, n, lines[n-1])
    print("PASS source lines, lesson fields and debug evidence")
    return [base + p for p in paths], lessons, case


# Select every archived tick and collect actual widget values in the page.
# A single call per group avoids thousands of browser round trips.
COLLECT = """(root,count)=>{
  const q=s=>root.querySelector(s)
  const values=s=>Array.from(root.querySelectorAll(s),e=>e.textContent)
  const step=q('#rleScene')
  const capture=i=>{
    step.value=String(i)
    step.dispatchEvent(new Event('change',{bubbles:true}))
    return {
      tick:root.dataset.tick,mode:root.dataset.mode,event:root.dataset.event,
      labels:values('.rlRaw b'),rows:values('.rlRaw code'),totals:values('[data-total]'),
      flags:values('[data-signal]'),payload:values('.rlPayload b'),words:values('.rlPayload code'),
      cards:Array.from(root.querySelectorAll('[data-run]'),c=>[c.dataset.status,c.querySelector('b').textContent,c.querySelector('span').textContent]),
      disabled:q('#rleNext').disabled,halt:!q('#rleHalt').hidden,missing:q('#rleFault').disabled
    }
  }
  return Array.from({length:count},(_,i)=>capture(i))
}"""


def verify(rows, fault):
    assert len(rows) == (258 if fault else 265)
    sent = []
    for n, row in enumerate(rows):
        stopped = fault and n == 257
        assert row["tick"] == str(n) and row["mode"] == ("fault" if fault else "normal")
        assert row["event"] == ("matching" if n < 257 else "mismatch" if n == 257 else "normal-only")
        assert row["missing"] == (n > 257) and row["halt"] == stopped
        assert row["disabled"] == (stopped or n == 264)
        assert len(row["rows"]) == len(row["labels"]) == (2 if n < 257 else 3 if n == 257 else 1)
        for j, (label, text) in enumerate(zip(row["labels"], row["rows"])):
            name, line = re.fullmatch(r"(.*) 第 (\d+) 行", label).groups()
            assert name == ("rle.fault.log" if j else "rle.log")
            assert original[int(j > 0)][int(line)-1] == text
            if j < 2:
                assert text.startswith(f"TRACE tick={n} ")
        if n == 257:
            assert row["rows"][-1] == "FATAL: timeline.sv:43: EARLY_LAST tick=257 accepted=255 run=0 expected=0 got=1"
        v = dict(z.split("=") for z in row["rows"][int(fault)].split()[1:])
        assert row["flags"] == [k + "=" + v[k] for k in ("sv","sr","sl","take","mv","mr","ml","send")]
        assert row["totals"] == [v["samples"], v["runs"], str(sum(int(p["ml"]) for p in sent))]
        assert row["payload"] == ["第 " + str(int(v["samples"]) + 1) + " 个" if v["sv"] == "1" else "—",
                                  "长度 " + v["mc"] if v["mv"] == "1" else "—"]
        assert row["words"] == [v[p+"d"].upper() if v[p+"v"] == "1" else "—" for p in "sm"]
        cards = [["sent", "长度 " + p["mc"], "ml=" + p["ml"]] for p in sent]
        if v["mv"] == "1":
            cards.append(["fault" if stopped else "active", "长度 " + v["mc"], "ml=" + v["ml"]])
        assert row["cards"] == cards + [["future","—","—"]] * (3 - len(cards))
        if v["send"] == "1" and not stopped:
            sent.append(v)
    assert [(p["tick"], p["mc"], p["ml"]) for p in sent] == (
        [] if fault else [("259","255","0"),("261","1","1"),("263","1","1")])


def corrupt_pairs():
    pairs = [(bad,good), (good,good), (bad,bad), ("",bad), (good,"")]
    for log, changes in [(good, [
        ("TRACE tick=255 ", "TRACE tick=256 "), ("TRACE tick=264 ", "TRACE tick=265 "),
        ("rst_n=0","rst_n=1"), ("sv=1","sv=0"), ("sr=0","sr=1"), ("sd=a5a55a5a","sd=00000000"),
        ("sl=1","sl=0"), ("mv=1","mv=0"), ("mr=0","mr=1"), ("md=a5a55a5a","md=00000000"),
        ("mc=255","mc=0"), ("ml=1","ml=0"), ("take=1","take=0"), ("send=1","send=0"),
        ("samples=256","samples=255"), ("runs=2","runs=3"), ("runs=3 frames=2","runs=3 frames=3"),
        ("PASS rle |","FAIL rle |"), ("TRACE tick=3 ","TRACE tick=3 \nTRACE tick=3 ")
    ]), (bad, [
        ("mv=1 mr=0","mv=1 mr=1"), ("mc=255 ml=1","mc=255 ml=0"), ("EARLY_LAST","EARLY"),
        ("accepted=255 run=0","accepted=256 run=0"), ("timeline.sv:43","timeline.sv:44"),
        ("Time: 2581","Time: 2580"), ("EXIT 1","EXIT 0"), ("DETECTED rle |","PASS rle |"),
        ("FATAL:", "FATAL: timeline.sv:43: invalid\nFATAL:")
    ])]:
        head, cmd, tail = log.partition("$ vvp -N timeline.vvp")
        for a,b in changes:
            modified = head + cmd + tail.replace(a,b,1)
            assert modified != log, a
            pairs.append((modified,bad) if log == good else (good,modified))
    pairs.extend([
        (good.replace("$ vvp -N timeline.vvp","$ vvp -N other.vvp"),bad),
        (good,bad.replace("e7fedcef","00000000")),
        (good,bad.replace("Scratch only:","Original:")),
        (good,bad.replace("EXIT 0\n\n$ vvp -N timeline.vvp","EXIT 1\n\n$ vvp -N timeline.vvp")),
        (good.replace(" -s timeline -o "," -s other -o "),bad)
    ])
    assert all(pair != (good,bad) for pair in pairs)
    return pairs


def run(base):
    (normal_url, fault_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "rle.js": HERE/"rle.js", "rle.css": HERE/"rle.css"}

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
        host = q("#rleLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#rleLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "255"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/rle", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("rle-" + name + ".png")))

        def tick(n):
            q("#rleScene").select_option(str(n))
            assert host.get_attribute("data-tick") == str(n)

        def fail():
            q("#rleDiff").click()
            assert host.get_attribute("data-tick") == "257"
            assert host.get_attribute("data-mode") == "fault"
            assert q("#rleNext").is_disabled() and q("#rleHalt").is_visible()
            assert q('[data-total="runs"]').inner_text() == "0"
            assert q('[data-signal="ml"]').inner_text() == "ml=1"
            assert q('[data-signal="send"]').inner_text() == "send=0"
            assert "EARLY_LAST tick=257" in q(".rlRaw code").last.text_content()

        for w in (1440, 360, 320):
            pg.set_viewport_size({"width": w, "height": 920})
            visit()
            assert q("#rleScene option").count() == 265
            if w == 320:
                grab("start-320")
            q("#rleNext").click()
            assert host.get_attribute("data-tick") == "256"
            assert q('[data-signal="sl"]').inner_text() == "sl=1"
            assert q('[data-signal="sr"]').inner_text() == "sr=0"
            assert q('[data-side="m"] .rlPayload b').inner_text() == "—"
            for n, wrong, right in [(256,1,0), (258,1,0), (259,256,255), (262,2,1)]:
                tick(n)
                assert host.get_attribute("data-predict") == "open"
                q(f'[data-rle-answer="{wrong}"]').click()
                assert "再想一想" in q("#rleHint").inner_text()
                fit()
                if n == 256 and w == 320:
                    grab("hint-320")
                q(f'[data-rle-answer="{right}"]').click()
                assert host.get_attribute("data-predict") == "revealed"
                assert "答对了" in q("#rleAsk").inner_text()
                q("#rleRetry").click()
                assert host.get_attribute("data-predict") == "open"
                q(f'[data-rle-answer="{right}"]').click()
                q("#rleInspect").click()
                assert host.get_attribute("data-tick") == str(n+1)
            q("#rleLog summary").click()
            verify(host.evaluate(COLLECT, 265), False)
            assert q("#rleNext").is_disabled() and q("#rleFault").is_disabled()
            assert "仅显示原版" in q("#rleCompare").inner_text()
            fit()
            q("#rleLog summary").click()
            if w == 360:
                grab("final-360")
            q('[data-rle-tick="255"]').click()
            q("#rleFault").click()
            verify(host.evaluate(COLLECT, 258), True)
            fit()
            q("#rlePrev").click()
            assert host.get_attribute("data-tick") == "256"
            assert "相同" in q("#rleCompare").inner_text()
            q("#rleNext").click()
            q("#rleNormal").click()
            assert q('[data-signal="ml"]').inner_text() == "ml=0"
            assert q("#rleNext").is_enabled()
            tick(0)
            assert q("#rlePrev").is_disabled()
            fail()
            fit()
            if w != 360:
                grab("fault-" + str(w))
            if w == 360:
                pg.evaluate("document.documentElement.classList.add('dark')")
                q("#rleLog summary").click()
                fit()
                grab("log-dark-360")
            q('[data-rle-tick="260"]').click()
            assert host.get_attribute("data-mode") == "normal"
            pg.reload()
            wait("project/rle")
            if not LIVE:
                pg.evaluate("window.remount()")
                wait("project/rle")
                pg.evaluate("window.restart({files:[]})")
                q("#rleLab[data-state=error]").wait_for()
            else:
                q("#sourceCode .codebody").first.wait_for()
                for lesson in lessons:
                    path = "lesson/" + lesson["id"]
                    q(f'.related a[href="#/{path}"]').first.click()
                    wait(path)
                    fail()
                    q("#rleLog summary").click()
                    fit()
                    answer = lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/rle"]').click()
                    wait("project/rle")
                q('a[href="#/debug/rle"]').first.click()
                q('#main[data-route="debug/rle"] .evidence').wait_for()
                assert host.count() == 0
                assert q(".evidence code").all_text_contents() == case["lines"]
                q('[data-action="evidence:2"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:3"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip() == bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/rle"]').click()
                wait("project/rle")
            print(w, "PASS 265 normal + 258 fault ticks, signals, counts, predictions, source lines",
                  "+ project, lessons, debug" if LIVE else "in offline page")

        if LIVE:
            assert {normal_url, fault_url, base + "/rle.js", base + "/rle.css"} <= seen
            stalled = []
            pg.route(fault_url, lambda r: stalled.append(r), times=1)
            with pg.expect_request(fault_url):
                pg.goto(base + "/#/lesson/rle-count")
            q('#main[data-route="lesson/rle-count"] #rleLab[data-state=loading]').wait_for()
            visit("lesson/rle-last")
            [old] = stalled
            old.fulfill(json={"text": "stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/rle-last")
        overrides.update({normal_url: good.replace("\n","\r\n"), fault_url: bad.rstrip("\n")})
        visit()
        fail()
        pairs = corrupt_pairs()
        for i, (a,b) in enumerate(pairs):
            overrides.update({normal_url:a, fault_url:b})
            try:
                visit("lesson/rle-count" if i % 2 else "lesson/rle-last", "error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#rleScene").count() == 0 and q("#rleLab [role=alert]").is_visible()
        print("Malformed, swapped or missing log pairs rejected:", len(pairs))
        overrides.clear()
        visit()
        fail()
        assert not errors, errors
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

    with tempfile.TemporaryDirectory(prefix="ic-rle-ui-") as tmp:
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
