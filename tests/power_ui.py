"""Power timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/power" if LIVE else HERE.parent / "v10-project/power"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("power.log", "power.fault.log")]
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/power.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {powerWidget} from './power.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'power',logKey:'normal',files:[{path:'logs/power.fault.log',key:'fault'}]}
window.restart=(override={})=>{a.innerHTML=powerWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=powerWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["power-count", "power-fault"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "power"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/power.fault.log"]
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad]
        chapters = data["chapters"]
        lessons = [r for c in chapters for r in c["lessons"] if r["id"] in ids]
        [case] = [d for d in data["faults"] if d["project"] == "power"]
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
        assert row.keys() == example.keys() and row["project"] == "power"
        assert row["quiz"].keys() == example["quiz"].keys()
        assert all(b.keys() == example["body"][0].keys() for b in row["body"])
        assert row["url"] == source["repo"] + "/tree/" + source["commit"]
    assert case["path"] == "labs/power/logs/power.fault.log"
    pieces = r"^(AFTER tick=3 |TRACE tick=4 |AFTER tick=4 |TRACE tick=5 )"
    normal, fault = [[line for line in log if re.match(pieces,line)] for log in original]
    assert fault == case["lines"] and len(fault) == len(normal) == 4
    assert next(i for i, p in enumerate(zip(normal,fault)) if p[0] != p[1]) == case["answer"] == 2
    assert "DEADLINE PASS trials=81 advances=54 expired=27" in good
    for f, anchors in {
        "timeline.sv": {15:"accept_pg", 22:"pg_progress", 23:"|=>", 24:"ACK_LOST", 30:"fault |->",
                        33:"new_fault |=>", 47:"TRACE tick", 57:"@(posedge clk)", 59:"AFTER tick"},
        "vendor/power/rtl/power_island_fsm.sv": {25:"cfg_timeout<2", 26:"!fault", 32:"assign isolate",
                 33:"assign ready",41:"fault && state!=FAULT",45:"fault_events",53:"if(power_good)",
                 54:"timeout_limit", 57:"phase_timer",75:"clear_fault && !fault"},
        "deadline.sv": {70:"settings[0]",73:"i<9",74:"p<=3",75:"delay=-1",81:"DEADLINE PASS"}
    }.items():
        lines = (LAB / f).read_text(encoding="utf8").splitlines()
        for n, text in anchors.items():
            assert text in lines[n-1], (f, n, lines[n-1])
    print("PASS source line references, deadline matrix, lesson and debug evidence")
    return [base + p for p in paths], lessons, case


COLLECT = """(root,count)=>{
  const q=s=>root.querySelector(s)
  const values=s=>Array.from(root.querySelectorAll(s),e=>e.textContent)
  const step=q('#powerScene')
  const capture=i=>{
    step.value=String(i)
    step.dispatchEvent(new Event('change',{bubbles:true}))
    return {
      tick:root.dataset.tick,mode:root.dataset.mode,event:root.dataset.event,
      labels:values('.pwRaw b'),rows:values('.pwRaw code'),
      inputs:values('[data-input]'),states:values('[data-sample] b'),outputs:values('[data-field] b'),
      opportunities:values('[data-opportunity] b'),window:q('#powerWindow p').textContent,
      active:q('[data-current=true]')?.dataset.opportunity,
      disabled:q('#powerNext').disabled,halt:!q('#powerHalt').hidden,missing:q('#powerFault').disabled
    }
  }
  return Array.from({length:count},(_,i)=>capture(i))
}"""


def verify(rows, fault):
    names = "OFF POWERING CLOCKING RELEASE RUN SHUTDOWN FAULT".split()
    fields = "pe ce rel iso ready latched events".split()
    assert len(rows) == (6 if fault else 27)
    start = 0
    before = []
    for n,row in enumerate(rows):
        stopped = fault and n == 5
        assert row["tick"] == str(n) and row["mode"] == ("fault" if fault else "normal")
        assert row["event"] == ("match" if n<4 else "difference" if n==4 else "fatal" if n==5 else "normal-only")
        assert row["missing"] == (n > 5) and row["halt"] == stopped
        assert row["disabled"] == (stopped or n == 26)
        assert len(row["rows"]) == len(row["labels"]) == (4 if n <= 5 else 2)
        for j, (label, text) in enumerate(zip(row["labels"], row["rows"])):
            name, line = re.fullmatch(r"(.*) 第 (\d+) 行", label).groups()
            assert name == ("power.fault.log" if j>=2 else "power.log")
            assert original[int(j>=2)][int(line)-1] == text
            if j == 3 and n == 5:
                assert "pg_progress: ACK_LOST tick=5 expected=2 got=6" in text
            else:
                assert text.startswith(("TRACE" if j%2==0 else "AFTER") + f" tick={n} ")
        idx = 2 if fault else 0
        a = dict(z.split("=") for z in row["rows"][idx].split()[1:])
        b = {} if stopped else dict(z.split("=") for z in row["rows"][idx+1].split()[1:])
        before.append(a)
        def desc(v):
            return v["state"] + " · " + names[int(v["state"])] if v else "无记录"
        assert row["states"] == [desc(a),desc(b)]
        assert row["inputs"] == [k+"="+a[k] for k in ("rst_n","on","off","pg","ck","rd","fault","clear")]
        assert row["outputs"] == [a[k]+" → "+b.get(k,"—") for k in fields]
        stage = {"1":"pg","2":"ck","3":"rd"}.get(a["state"])
        limit = max(2,int(a["limit"]))
        assert f'配置 limit={a["limit"]} · 有效上限 {limit} 拍' in row["window"]
        if stage:
            if n == 0 or a["state"] != before[n-1]["state"]:
                start = n
            actual = [stage + "=" + v[stage] for v in before[start:]]
            assert row["opportunities"] == actual + [stage+"=—"] * (limit-len(actual))
            assert row["active"] == str(len(actual))
        else:
            assert not row["opportunities"] and not row.get("active")
    if fault:
        assert rows[4]["states"] == ["1 · POWERING","6 · FAULT"]
        assert rows[5]["states"] == ["6 · FAULT","无记录"]
    else:
        assert rows[4]["states"] == ["1 · POWERING", "2 · CLOCKING"]
        assert rows[12]["states"] == ["4 · RUN","6 · FAULT"]
        assert rows[12]["outputs"] == ["0 → 0","0 → 0","0 → 0","1 → 1","0 → 0","0 → 1","0 → 1"]
        assert rows[14]["outputs"][-2:] == ["1 → 0","1 → 1"]
        assert rows[18]["outputs"][-1] == "1 → 2"
        assert rows[24]["outputs"][3] == "0 → 1"


def corrupt_pairs():
    pairs = [(bad,good), (good,good), (bad,bad), ("",bad), (good,"")]
    for log, changes in [(good, [
        ("TRACE tick=1 ","TRACE tick=0 "), ("AFTER tick=26 ", "AFTER tick=27 "),
        ("rst_n=0","rst_n=1"), ("limit=1","limit=2"), ("on=1","on=0"), ("off=1","off=0"),
        ("pg=1","pg=0"), ("ck=1","ck=0"), ("rd=1","rd=0"), ("fault=1","fault=0"),
        ("clear=1","clear=0"), ("state=6","state=5"), ("pe=1","pe=0"), ("ce=1","ce=0"),
        ("rel=1","rel=0"), ("iso=0","iso=1"), ("ready=1","ready=0"), ("latched=1","latched=0"),
        ("events=2","events=1"), ("TRACE tick=3 ", "TRACE tick=3 \nTRACE tick=3 "),
        ("TIMELINE PASS ticks=27","TIMELINE PASS ticks=26"), ("PASS power |","FAIL power |")
    ]), (bad, [
        ("state=6","state=2"), ("ACK_LOST","Other"), ("tick=5 expected=2","tick=4 expected=2"),
        ("timeline.sv:24","timeline.sv:25"), ("[65] %Fatal","[55] %Fatal"),
        ("[65] %Fatal","AFTER tick=5 state=0\n[65] %Fatal"), ("Aborting...",""),
        ("EXIT -6","EXIT 0"), ("DETECTED power |","PASS power |")
    ])]:
        head, cmd, tail = log.partition("$ ./obj_dir/Vtimeline")
        for a,b in changes:
            modified = head + cmd + tail.replace(a,b,1)
            assert modified != log, a
            pairs.append((modified,bad) if log == good else (good,modified))
    pairs.extend([
        (good.replace("$ ./obj_dir/Vtimeline","$ ./obj_dir/Vother"),bad),
        (good,bad.replace("06d3d91d","00000000")),
        (good,bad.replace("Scratch only:","Original:")),
        (good,bad.replace("EXIT 0\n\n$ ./obj_dir/Vtimeline","EXIT 1\n\n$ ./obj_dir/Vtimeline")),
        (good.replace("--assert -j 4 --top-module timeline","--no-assert -j 4 --top-module timeline"),bad)
    ])
    assert all(pair != (good,bad) for pair in pairs)
    return pairs


def run(base):
    (normal_url, fault_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "power.js": HERE/"power.js", "power.css": HERE/"power.css"}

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
        host = q("#powerLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#powerLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "3"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/power", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("power-" + name + ".png")))

        def tick(n):
            q("#powerScene").select_option(str(n))
            assert host.get_attribute("data-tick") == str(n)

        def fail():
            q("#powerFail").click()
            assert host.get_attribute("data-tick") == "5"
            assert host.get_attribute("data-mode") == "fault"
            assert q("#powerHalt").is_visible() and q("#powerNext").is_disabled()
            assert "ACK_LOST tick=5 expected=2 got=6" in q(".pwRaw code").last.text_content()
            assert q("[data-sample=post] b").text_content() == "无记录"
            assert q(".pwRaw code").nth(2).text_content().startswith("TRACE tick=5 ")
            assert q(".pwRaw code").count() == 4

        for w in (1440,360,320):
            pg.set_viewport_size({"width":w, "height":960})
            visit()
            assert q("#powerScene option").count() == 27
            fit()
            if w == 320:
                grab("start-320")
            for t,wrong,correct in ((3,1,0),(11,2,1),(13,0,1),(17,0,1)):
                tick(t)
                assert host.get_attribute("data-predict") == "open"
                q(f'[data-power-answer="{wrong}"]').click()
                assert q("#powerHint").text_content().startswith("再想想。")
                fit()
                q(f'[data-power-answer="{correct}"]').click()
                assert host.get_attribute("data-predict") == "revealed"
                q("#powerRetry").click()
                assert host.get_attribute("data-predict") == "open"
                q(f'[data-power-answer="{correct}"]').click()
                assert "答对了" in q("#powerAsk").text_content()
                q("#powerInspect").click()
                assert host.get_attribute("data-tick") == str(t+1)
            q("#powerLog summary").click()
            verify(host.evaluate(COLLECT,27),False)
            fit()
            assert q("#powerNext").is_disabled() and "停止" in q("#powerCompare").text_content()
            q('[data-power-tick="12"]').click()
            q("#powerLog summary").click()
            assert q('[data-field="iso"] b').text_content() == "1 → 1"
            assert q('[data-field="latched"] b').text_content() == "0 → 1"
            fit()
            if w==320:
                grab("fault-input-320")
            q("#powerDiff").click()
            assert host.get_attribute("data-tick") == "4"
            assert q('[data-sample="post"] b').text_content() == "6 · FAULT"
            assert q(".pwPair b").all_text_contents() == ["原版 CLOCKING","注错 FAULT"]
            fit()
            if w!=360:
                grab("difference-"+str(w))
            q("#powerNormal").click()
            assert q('[data-sample="post"] b').text_content() == "2 · CLOCKING"
            q("#powerFault").click()
            verify(host.evaluate(COLLECT,6),True)
            q("#powerPrev").click()
            assert host.get_attribute("data-tick") == "4"
            q("#powerNext").click()
            assert host.get_attribute("data-tick") == "5" and q("#powerNext").is_disabled()
            fail()
            q("#powerLog summary").click()
            fit()
            if w==360:
                pg.evaluate("document.documentElement.classList.add('dark')")
                assert host.evaluate("n=>getComputedStyle(n).colorScheme") == "dark"
                grab("assertion-360")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q('[data-power-tick="18"]').click()
            assert host.get_attribute("data-mode") == "normal"
            assert "超时" in q("#powerExplain").text_content()
            tick(20)
            assert "limit=1 · 有效上限 2 拍" in q("#powerWindow").text_content()
            tick(0)
            assert q("#powerPrev").is_disabled()
            fit()
            pg.reload()
            wait("project/power")
            if not LIVE:
                pg.evaluate("window.remount()")
                wait("project/power")
                pg.evaluate("window.restart({files:[]})")
                q("#powerLab[data-state=error]").wait_for()
            else:
                q("#sourceCode .codebody").first.wait_for()
                for lesson in lessons:
                    path = "lesson/" + lesson["id"]
                    q(f'.related a[href="#/{path}"]').first.click()
                    wait(path)
                    fail()
                    q("#powerLog summary").click()
                    fit()
                    answer = lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/power"]').click()
                    wait("project/power")
                q('a[href="#/debug/power"]').first.click()
                q('#main[data-route="debug/power"] .evidence').wait_for()
                assert host.count() == 0
                assert q(".evidence code").all_text_contents() == case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip() == bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/power"]').click()
                wait("project/power")
            print(w, "PASS 27 normal + 6 fault ticks, signals, counts, predictions, source lines",
                  "+ project, lessons, debug" if LIVE else "in offline page")

        if LIVE:
            assert {normal_url, fault_url, base + "/power.js", base + "/power.css"} <= seen
            stalled = []
            pg.route(fault_url, lambda r: stalled.append(r), times=1)
            with pg.expect_request(fault_url):
                pg.goto(base + "/#/lesson/power-count")
            q('#main[data-route="lesson/power-count"] #powerLab[data-state=loading]').wait_for()
            visit("lesson/power-fault")
            [old] = stalled
            old.fulfill(json={"text": "stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/power-fault")
        overrides.update({normal_url: good.replace("\n","\r\n"), fault_url: bad.rstrip("\n")})
        visit()
        fail()
        pairs = corrupt_pairs()
        for i, (a,b) in enumerate(pairs):
            overrides.update({normal_url:a, fault_url:b})
            try:
                visit("lesson/power-count" if i % 2 else "lesson/power-fault", "error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#powerScene").count() == 0 and q("#powerLab [role=alert]").is_visible()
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

    with tempfile.TemporaryDirectory(prefix="ic-power-ui-") as tmp:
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
