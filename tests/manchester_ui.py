"""Manchester timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/manchester" if LIVE else HERE / "manchester"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE / "output/playwright"
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("manchester.log", "manchester.fault.log")]
matrix = (LAB / "logs/pairs.txt").read_text(encoding="utf8")
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/manchester.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {manchesterWidget} from './manchester.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'manchester',logKey:'normal',files:[{path:'logs/manchester.fault.log',key:'fault'},{path:'logs/pairs.txt',key:'matrix'}]}
window.restart=(override={})=>{a.innerHTML=manchesterWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=manchesterWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["manchester-pairs", "manchester-phase"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "manchester"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/manchester.fault.log"]
        [samples] = [f for f in project['files'] if f['path'] == 'logs/pairs.txt']
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"],samples["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad, matrix]
        lessons = [r for c in data["chapters"] for r in c["lessons"] if r["id"] in ids]
        [case] = [r for r in data["faults"] if r["project"] == "manchester"]
        assert case["key"] == fault["key"]
    else:
        paths = ["/normal", "/fault", "/matrix"]
        lessons = read(HERE / "lessons.json")
        case = read(HERE / "debug.json")
    meta = read(LAB / "source.json")
    assert sorted(r["id"] for r in lessons) == ids
    for row in lessons:
        assert row["project"] == "manchester" and row["url"] == meta["repo"] + "/tree/" + meta["commit"]
    assert case["path"] == "labs/manchester/logs/manchester.fault.log" and case["answer"] == 2
    assert [original[1][i-1] for i in (13,14,15,22)] == case["lines"]
    assert original[0][165:167] == case["lines"][:2] and original[0][167] != case["lines"][2]
    return [base+path for path in paths], lessons, case


def corrupted():
    cases = [("",bad,matrix),(good,"",matrix),(bad,good,matrix),(good,good,matrix),(good,bad,"")]
    for i, tests in enumerate((
        [("TRACE tick=0","TRACE tick=2"),("wire=1","wire=0"), ("slot=1","slot=0"),
         ("$ python3 scripts/run_all.py","$ true"),("ALL MODEL CHECKS PASSED","ALL MODEL CHECKS SKIPPED"),
         ("rows=32","rows=33"),("masks=4096","masks=32"),("rows=3241","rows=3240"),
         ("TRACE tick=3 ","TRACE tick=4 "),("locked=1","locked=0"),("checked=3","checked=2"),
         ("AFTER tick=28","AFTER tick=29"),("306000","307000"),("PASS manchester |","FAIL manchester |")],
        [("303153ed","00000000"),("en_d -> en","en_d -> 0"),("next_slot=1","next_slot=0"),
         ("EXIT 0\n\n$ vvp","EXIT 1\n\n$ vvp"), ("$ vvp -N","$ vvp -B"),
         ("delayed=0 dec=1","delayed=0 dec=0"),("viol=1","viol=0"),("illegal_pair=1","illegal_pair=0"),
         ("FATAL: timeline","TRACE tick=6\nFATAL: timeline"),
         ("FATAL: timeline",""), ("66000","76000"), ("EXIT 1","EXIT 0"),("DETECTED manchester |","PASS manchester |")],
        [("0 0 00 01 01","0 0 00 01 00"),("0 0 10 01 11","0 0 01 01 11"),
         ("1 3 11 10 01","1 3 11 10 10"), ("1 1 2\n","1 1 5\n")]
    )):
        for old,new in tests:
            three=[good,bad,matrix]
            assert old in three[i],old
            three[i]=three[i].replace(old,new,1)
            cases.append(tuple(three))
    return cases


COLLECT="""(root,k)=>{
  const q=s=>root.querySelector(s)
  const range=q('#manchesterRange')
  range.value=String(k)
  range.dispatchEvent(new Event('input',{bubbles:true}))
  const read=s=>q('#manchester'+s).textContent
  return {
    tick:root.dataset.tick,mode:root.dataset.mode,wire:read('Wire'),gate:read('Gate'),pair:read('Pair'),
    tx:read('Tx'),en:read('Enable'),out:read('Output'),halted:!q('#manchesterHalt').hidden,
    raw:Array.from(root.querySelectorAll('.mcRaw code'),e=>e.textContent)
  }
}"""


def check_samples(samples,which):
    expected=original[which]
    assert len(samples)==(6 if which else 30)
    pair=''
    for t,s in enumerate(samples):
        assert s["tick"]==str(t) and s["mode"]==("fault" if which else "normal")
        assert s["halted"]==(which==1 and t==5)
        rows=[(i,line) for i,line in enumerate(expected,1) if line.startswith((f'TRACE tick={t} ',f'AFTER tick={t} '))]
        assert len(s["raw"])==(4 if t<=5 else 2)
        for i,line in rows:
            assert f"{i}　{line}" in s["raw"]
        pre,post=[dict(x.split("=") for x in line.split()[1:]) for _,line in rows]
        assert s["wire"]==pre["wire"] and s["gate"].startswith("dec="+pre["dec"])
        assert s["tx"]==post["tx"] and s["en"].startswith("en="+pre["en"])
        if pre["dec"]=='1':
            pair+=pre["wire"]
        assert s["pair"]==pair.ljust(2,'·')
        if len(pair)==2:
            assert post["valid"]=='1' and '交付 '+post["bit"] in s["out"]
            pair=''
        for label,key in [("valid=","valid"),("违规 ","viol"),("已比较 ","checked"),("锁定 ","locked")]:
            assert label+post[key] in s["out"]


SWEEP="""root=>{
  const q=s=>root.querySelector('#manchester'+s)
  const choice=(id,value)=>{
    const e=q(id)
    e.value=String(value)
    e.dispatchEvent(new Event('change',{bubbles:true}))
  }
  const results=[]
  for(let bit=0;bit<2;bit++){
    choice('Bit',bit)
    for(let pause=0;pause<4;pause++){
      choice('Pause',pause)
      for(let m=0;m<4;m++){
        const mask=m.toString(2).padStart(2,'0')
        for(const i of [0,1]){
          const b=q('Flip'+i)
          if((b.getAttribute('aria-pressed')==='true')!==(mask[i]==='1'))b.click()
        }
        results.push([q('Matrix').dataset.row,q('Lookup').textContent,q('Row').textContent,
          Array.from(q('Tapes').querySelectorAll('b'),b=>b.textContent)])
      }
    }
  }
  return results
}"""


def check_sweep(rows):
    assert len(rows)==len(matrix.splitlines())==32
    for i,(n,summary,raw,tapes) in enumerate(rows):
        bit,_,_,tx,rx,data,viol,tick=matrix.splitlines()[i].split()
        assert int(n)==i+1 and f"第 {tick} 拍交付 {data}" in summary and f"违规 {viol}" in summary
        assert raw.endswith('　'+matrix.splitlines()[i]) and tapes==[tx,rx]
        assert ('数据相同' if bit==data else '数据改变') in summary


def run(base):
    (normal_url, fault_url, matrix_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad, matrix_url:matrix}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "manchester.js": HERE/"manchester.js", "manchester.css": HERE/"manchester.css"}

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
        host = q("#manchesterLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#manchesterLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "0"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/manchester", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("manchester-" + name + ".png")))

        def tick(t,mode="normal"):
            assert host.get_attribute("data-tick")==str(t)
            assert host.get_attribute("data-mode")==mode

        for width in [1440,768,390,320]:
            pg.set_viewport_size({"width":width,"height":950})
            visit()
            fit()
            tick(0)
            assert q("#manchesterPrev").is_disabled()
            q("#manchesterNext").click()
            tick(1)
            q("#manchesterPrev").click()
            tick(0)
            check_samples([host.evaluate(COLLECT,t) for t in range(30)],0)
            assert q("#manchesterNext").is_disabled()
            q("#manchesterFault").click()
            tick(5,"fault")
            assert not q('[data-mc-tick="6"]').count()
            check_samples([host.evaluate(COLLECT,t) for t in range(6)],1)
            assert q("#manchesterNext").is_disabled()
            q("#manchesterDiff").click()
            tick(2,"fault")
            assert "dec=1" in q("#manchesterExplain").text_content()
            assert q("#manchesterHalt").is_hidden()
            fit()
            if width in (1440,390):
                grab("diff-"+str(width))
            q("#manchesterNormal").click()
            tick(2)
            assert "dec=0" in q("#manchesterExplain").text_content()
            q('[data-mc-tick="28"]').click()
            tick(28)
            q("#manchesterFail").click()
            tick(5,"fault")
            assert "VALID_MISMATCH tick=5 expected=0 actual=1 illegal_pair=1" in q("#manchesterHalt").text_content()
            assert q("#manchesterMatrix").get_attribute("data-row")=="1"
            q('#manchesterFlip0').click()
            q('#manchesterFlip1').click()
            assert "数据改变" in q("#manchesterLookup").text_content() and "违规 0" in q("#manchesterLookup").text_content()
            assert q("#manchesterMatrix").get_attribute("data-row")=="4"
            check_sweep(host.evaluate(SWEEP))
            tick(5,"fault")
            q("#manchesterReset").click()
            assert q("#manchesterMatrix").get_attribute("data-row")=="1"
            if width==390:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("failure-dark")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q("#manchesterLog summary").click()
            fit()
            q('#manchesterNormal').click()
            tick(5)
            q('#manchesterNext').click()
            tick(6)
            assert '交付 0' in q('#manchesterOutput').text_content()
            if LIVE:
                for lesson in lessons:
                    visit("lesson/"+lesson["id"])
                    q("#manchesterDiff").click()
                    tick(2,"fault")
                    fit()
                    answer=lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/manchester"]').click()
                    wait("project/manchester")
                q('a[href="#/debug/manchester"]').first.click()
                q('#main[data-route="debug/manchester"] .evidence').wait_for()
                assert not host.count() and q(".evidence code").all_text_contents()==case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip()==bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/manchester"]').click()
                wait("project/manchester")
            print(width,"PASS 30 + 6 clock edges and 32 measured pairs", "integrated" if LIVE else "isolated",flush=True)

        if LIVE:
            assert {normal_url,fault_url,matrix_url,base+"/manchester.js",base+"/manchester.css"} <= seen
            stalled=[]
            pg.route(fault_url,lambda r:stalled.append(r),times=1)
            with pg.expect_request(fault_url):
                pg.goto(base+"/#/lesson/manchester-pairs")
            q('#main[data-route="lesson/manchester-pairs"] #manchesterLab[data-state=loading]').wait_for()
            visit("lesson/manchester-phase")
            [old]=stalled
            old.fulfill(json={"text":"stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/manchester-phase")
        else:
            pg.evaluate("window.remount()")
            wait("project/manchester")
            pg.evaluate("window.restart({files:[]})")
            q("#manchesterLab[data-state=error]").wait_for()
        overrides.update({normal_url:good.replace("\n","\r\n"),fault_url:bad.rstrip("\n")})
        visit()
        pairs=corrupted()
        for i,(a,b,m) in enumerate(pairs):
            overrides.update({normal_url:a,fault_url:b,matrix_url:m})
            try:
                visit("lesson/manchester-pairs" if i%2 else "lesson/manchester-phase","error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#manchesterNext").count()==0 and q("#manchesterLab [role=alert]").is_visible()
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

    with tempfile.TemporaryDirectory(prefix="ic-manchester-ui-") as tmp:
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
