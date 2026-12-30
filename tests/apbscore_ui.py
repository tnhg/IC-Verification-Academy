"""APB4 scoreboard timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/apbscore" if LIVE else HERE / "apbscore"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE / "output/playwright"
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("apbscore.log", "apbscore.fault.log")]
matrix = (LAB / "logs/coverage.csv").read_text(encoding="utf8")
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/apbscore.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {apbscoreWidget} from './apbscore.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'apbscore',logKey:'normal',files:[{path:'logs/apbscore.fault.log',key:'fault'},{path:'logs/coverage.csv',key:'matrix'}]}
window.restart=(override={})=>{a.innerHTML=apbscoreWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=apbscoreWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["apb-merge", "apb-scoreboard"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "apbscore"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/apbscore.fault.log"]
        [samples] = [f for f in project['files'] if f['path'] == 'logs/coverage.csv']
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"],samples["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad, matrix]
        lessons = [r for c in data["chapters"] for r in c["lessons"] if r["id"] in ids]
        [case] = [r for r in data["faults"] if r["project"] == "apbscore"]
        assert case["key"] == fault["key"]
    else:
        paths = ["/normal", "/fault", "/matrix"]
        lessons = read(HERE / "lessons.json")
        case = read(HERE / "debug.json")
    meta = read(LAB / "source.json")
    assert sorted(r["id"] for r in lessons) == ids
    for row in lessons:
        assert row["project"] == "apbscore" and row["url"] == meta["repo"] + "/tree/" + meta["commit"]
    assert case["path"] == "labs/apbscore/logs/apbscore.fault.log" and case["answer"] == 2
    assert [original[1][i-1] for i in (45,46,47,48)] == case["lines"]
    assert original[0][207:209] == case["lines"][:2] and original[0][209] != case["lines"][2]
    return [base+path for path in paths], lessons, case


def corrupted():
    cases = [("",bad,matrix),(good,"",matrix),(bad,good,matrix),(good,good,matrix),(good,bad,"")]
    for i, tests in enumerate((
        [("TRACE tick=0","TRACE tick=2"),("REPLAY err_test 3","REPLAY err_test 2"),
         ("31 / 31","30 / 31"),("132664","132663"),("PASS apbscore","FAIL apbscore")],
        [("AFTER tick=8","AFTER tick=9"),("READ_MISMATCH","READ_OK"),("data_idx ^","data_idx |"),
         ("actual=55667788","actual=11bb33dd"),("EXIT 1","EXIT 0"),("DETECTED apbscore","PASS apbscore")],
        [("normal,reset_test,1","normal,reset_test,2"),("FAIL,275","PASS,275"),
         ("411,103","410,103"),("rd_with_wait_state","rd_double")]
    )):
        for old,new in tests:
            three=[good,bad,matrix]
            assert old in three[i],old
            three[i]=three[i].replace(old,new,1)
            cases.append(tuple(three))
    return cases


COLLECT="""(root,k)=>{
  const q=s=>root.querySelector(s)
  const range=q('#apbscoreRange')
  range.value=String(k)
  range.dispatchEvent(new Event('input',{bubbles:true}))
  return {
    tick:root.dataset.tick,mode:root.dataset.mode,halted:!q('#apbscoreHalt').hidden,
    values:Array.from(root.querySelectorAll('#apbscoreSignals [data-now=true]'),e=>e.textContent),
    raw:Array.from(root.querySelectorAll('.asRaw code'),e=>e.textContent)
  }
}"""


def check_samples(samples,which):
    expected=original[which]
    assert len(samples)==(10 if which else 30)
    for t,s in enumerate(samples):
        assert s["tick"]==str(t) and s["mode"]==("fault" if which else "normal")
        assert s["halted"]==(which==1 and t==9)
        rows=[(i,line) for i,line in enumerate(expected,1) if line.startswith((f'TRACE tick={t} ',f'AFTER tick={t} '))]
        for i,line in rows:
            assert f"{i}　{line}" in s["raw"]
        pre=dict(x.split("=") for x in rows[0][1].split()[1:])
        done=int(all(pre[k]=="1" for k in ('sel','en','ready')))
        assert s["values"]==[str(t),pre["sel"],pre["en"],pre["ready"],str(done),pre["count"]]


SWEEP="""root=>{
  const q=s=>root.querySelector('#apbscore'+s)
  const results=[]
  const choose=(id,value)=>{
    const e=q(id)
    e.value=String(value)
    e.dispatchEvent(new Event('change',{bubbles:true}))
  }
  for(const mode of ['normal','BUG_STRB','BUG_W1C']){
    choose('Variant',mode)
    for(const seed of Array.from(q('Seed').options,e=>e.value)){
      choose('Seed',seed)
      for(let mask=0;mask<32;mask++){
        for(let k=0;k<5;k++)q('Test'+k).checked=Boolean(mask&(1<<k))
        q('Test0').dispatchEvent(new Event('change',{bubbles:true}))
        results.push([mode,Number(seed),mask,q('Summary').textContent,
          Array.from(q('Bins').children,e=>Number(e.textContent)),Array.from(q('Rows').children,e=>e.textContent)])
      }
    }
  }
  return results
}"""


def check_sweep(rows):
    assert len(rows)==416
    table=matrix.splitlines()[1:]
    for mode,seed,mask,summary,hits,raw in rows:
        chosen=[(i,r) for i,r in enumerate(table,2) if r.startswith(mode+",")
            and seed in (0,int(r.split(",")[2])) and mask&(1<<["reset_test","strb_test","irq_w1c_test","err_test","rand_test"].index(r.split(",")[1]))]
        assert raw==[str(i)+"　"+r for i,r in chosen]
        counts=[sum(int(r.split(",")[n]) for _,r in chosen) for n in range(7,38)]
        assert hits==counts
        if not chosen:
            assert "至少选一项" in summary
            continue
        assert f"{sum(1 for n in counts if n)} / 31 桶" in summary
        assert f"{len(chosen)} 次运行 · {sum('FAIL' in r for _,r in chosen)} 次失败" in summary
        assert f"{sum(int(r.split(',')[6]) for _,r in chosen)} 个失配" in summary


def run(base):
    (normal_url, fault_url, matrix_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad, matrix_url:matrix}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "apbscore.js": HERE/"apbscore.js", "apbscore.css": HERE/"apbscore.css"}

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
        host = q("#apbscoreLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#apbscoreLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "0"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/apbscore", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("apbscore-" + name + ".png")))

        def tick(t,mode="normal"):
            assert host.get_attribute("data-tick")==str(t)
            assert host.get_attribute("data-mode")==mode

        for width in [1440,768,390,320]:
            pg.set_viewport_size({"width":width,"height":950})
            visit()
            fit()
            tick(0)
            assert q("#apbscorePrev").is_disabled()
            q("#apbscoreNext").click()
            tick(1)
            q("#apbscorePrev").click()
            tick(0)
            check_samples([host.evaluate(COLLECT,t) for t in range(30)],0)
            assert q("#apbscoreNext").is_disabled()
            q("#apbscoreFault").click()
            tick(9,"fault")
            assert not q('[data-score-tick="18"]').count()
            check_samples([host.evaluate(COLLECT,t) for t in range(10)],1)
            assert q("#apbscoreNext").is_disabled()
            q("#apbscoreDiff").click()
            tick(8,"fault")
            assert all(w in q("#apbscoreExplain").text_content() for w in ("11BB33DD","55667788"))
            assert q("#apbscoreHalt").is_hidden()
            fit()
            if width in (1440,390):
                grab("diff-"+str(width))
            q("#apbscoreNormal").click()
            tick(8)
            q('[data-score-tick="18"]').click()
            tick(18)
            q("#apbscoreFail").click()
            tick(9,"fault")
            assert "READ_MISMATCH" in q("#apbscoreHalt").text_content()
            q("#apbscoreVariant").select_option("BUG_STRB")
            assert "3 次失败" in q("#apbscoreSummary").text_content()
            q("#apbscoreBins [data-bucket='27']").click()
            assert "evt_during_w1c_clear" in q("#apbscoreBucket").text_content()
            assert q("#apbscorePick").input_value()=="27"
            q("#apbscorePick").select_option("26")
            assert q("#apbscoreBins [data-bucket='26']").get_attribute("aria-pressed")=="true"
            assert "back_to_back" in q("#apbscoreBucket").text_content()
            if width==390:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("failure-dark")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q("#apbscoreLog summary").click()
            q("#apbscoreMatrix summary").click()
            fit()
            q("#apbscoreMatrix summary").click()
            check_sweep(host.evaluate(SWEEP))
            tick(9,"fault")
            q("#apbscoreReset").click()
            assert "50 次运行 · 0 次失败" in q("#apbscoreSummary").text_content()
            q('#apbscoreNormal').click()
            tick(9)
            q('#apbscoreNext').click()
            tick(10)
            assert "故障日志止于第 9 拍" in q('.asRaw').text_content()
            if LIVE:
                for lesson in lessons:
                    visit("lesson/"+lesson["id"])
                    q("#apbscoreDiff").click()
                    tick(8,"fault")
                    fit()
                    answer=lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/apbscore"]').click()
                    wait("project/apbscore")
                q('a[href="#/debug/apbscore"]').first.click()
                q('#main[data-route="debug/apbscore"] .evidence').wait_for()
                assert not host.count() and q(".evidence code").all_text_contents()==case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip()==bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/apbscore"]').click()
                wait("project/apbscore")
            print(width,"PASS 30 + 10 clock edges and 416 selections", "integrated" if LIVE else "isolated",flush=True)

        if LIVE:
            assert {normal_url,fault_url,matrix_url,base+"/apbscore.js",base+"/apbscore.css"} <= seen
            stalled=[]
            pg.route(fault_url,lambda r:stalled.append(r),times=1)
            with pg.expect_request(fault_url):
                pg.goto(base+"/#/lesson/apb-merge")
            q('#main[data-route="lesson/apb-merge"] #apbscoreLab[data-state=loading]').wait_for()
            visit("lesson/apb-scoreboard")
            [old]=stalled
            old.fulfill(json={"text":"stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/apb-scoreboard")
        else:
            pg.evaluate("window.remount()")
            wait("project/apbscore")
            pg.evaluate("window.restart({files:[]})")
            q("#apbscoreLab[data-state=error]").wait_for()
        overrides.update({normal_url:good.replace("\n","\r\n"),fault_url:bad.rstrip("\n")})
        visit()
        pairs=corrupted()
        for i,(a,b,m) in enumerate(pairs):
            overrides.update({normal_url:a,fault_url:b,matrix_url:m})
            try:
                visit("lesson/apb-merge" if i%2 else "lesson/apb-scoreboard","error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#apbscoreNext").count()==0 and q("#apbscoreLab [role=alert]").is_visible()
        print("Malformed, swapped or missing evidence sets rejected:",len(pairs))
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

    with tempfile.TemporaryDirectory(prefix="ic-apbscore-ui-") as tmp:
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
