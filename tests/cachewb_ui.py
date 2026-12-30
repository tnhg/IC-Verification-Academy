"""Cache writeback timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/cachewb" if LIVE else HERE / "cachewb"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE / "output/playwright"
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("cachewb.log", "cachewb.fault.log")]
matrix = (LAB / "logs/masks.txt").read_text(encoding="utf8")
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/cachewb.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {cachewbWidget} from './cachewb.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'cachewb',logKey:'normal',files:[{path:'logs/cachewb.fault.log',key:'fault'},{path:'logs/masks.txt',key:'matrix'}]}
window.restart=(override={})=>{a.innerHTML=cachewbWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=cachewbWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["cache-lines", "cache-victim"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "cachewb"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/cachewb.fault.log"]
        [samples] = [f for f in project['files'] if f['path'] == 'logs/masks.txt']
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"],samples["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad, matrix]
        lessons = [r for c in data["chapters"] for r in c["lessons"] if r["id"] in ids]
        [case] = [r for r in data["faults"] if r["project"] == "cachewb"]
        assert case["key"] == fault["key"]
    else:
        paths = ["/normal", "/fault", "/matrix"]
        lessons = read(HERE / "lessons.json")
        case = read(HERE / "debug.json")
    meta = read(LAB / "source.json")
    assert sorted(r["id"] for r in lessons) == ids
    for row in lessons:
        assert row["project"] == "cachewb" and row["url"] == meta["repo"] + "/tree/" + meta["commit"]
    assert case["path"] == "labs/cachewb/logs/cachewb.fault.log" and case["answer"] == 2
    assert [original[1][i-1] for i in (37,38,42,47)] == case["lines"]
    assert original[0][466:468] == case["lines"][:2] and original[0][471] != case["lines"][2]
    return [base+path for path in paths], lessons, case


def corrupted():
    cases = [("",bad,matrix),(good,"",matrix),(bad,good,matrix),(good,good,matrix),(good,bad,"")]
    for i, tests in enumerate((
        [("TRACE tick=0","TRACE tick=2"),("bus=11223344","bus=55667788"),("ack=1","ack=0"),
         ("$ vvp cache_tb.vvp","$ true"),("*** PASS ***","*** SKIP ***"),
         ("4096 test-region words","4095 test-region words"),("TRACE tick=15 ","TRACE tick=14 "),
         ("tick=12 ready=1","tick=12 ready=0"),("beat=3","beat=4"),("PROBE PASS ticks=40","PROBE FAIL ticks=40"),
         ("AFTER tick=38","AFTER tick=39"),("406000","407000"),("PASS cachewb |","FAIL cachewb |")],
        [("3d34592f","00000000"),("victim_tag -> req_tag","victim_tag -> 0"),("base=30","base=10"),
         ("EXIT 0\n\n$ vvp","EXIT 1\n\n$ vvp"), ("$ vvp -N","$ vvp -B"),
         ("b=11ad33ef","b=55667788"),("ack=0","ack=1"),("we=1","we=0"),
         ("FATAL: probe","TRACE tick=18\nFATAL: probe"),
         ("FATAL: probe",""), ("186000","196000"), ("EXIT 1","EXIT 0"),("DETECTED cachewb |","PASS cachewb |")],
        [("0101 11223344","0101 112233ef"),("0001 11223344","0000 11223344"),
         ("11ad33ef 11ad33ef","11ad33ef 11ad3344"), ("55667788","55667789")]
    )):
        for old,new in tests:
            three=[good,bad,matrix]
            assert old in three[i],old
            three[i]=three[i].replace(old,new,1)
            cases.append(tuple(three))
    return cases


COLLECT="""(root,k)=>{
  const q=s=>root.querySelector(s)
  const range=q('#cachewbRange')
  range.value=String(k)
  range.dispatchEvent(new Event('input',{bubbles:true}))
  const read=s=>q('#cachewb'+s).textContent
  return {
    tick:root.dataset.tick,mode:root.dataset.mode,a:read('A'),b:read('B'),cpu:read('Cpu'),bus:read('Bus'),ack:read('Ack'),
    halted:!q('#cachewbHalt').hidden, words:Array.from(q('#cachewbWords').children,e=>e.dataset.kind),
    raw:Array.from(root.querySelectorAll('.cwRaw code'),e=>e.textContent)
  }
}"""


def check_samples(samples,which):
    expected=original[which]
    assert len(samples)==(18 if which else 40)
    for t,s in enumerate(samples):
        assert s["tick"]==str(t) and s["mode"]==("fault" if which else "normal")
        assert s["halted"]==(which==1 and t==17)
        rows=[(i,line) for i,line in enumerate(expected,1) if line.startswith((f'TRACE tick={t} ',f'AFTER tick={t} '))]
        assert len(s["raw"])==(4 if t<=17 else 2)
        for i,line in rows:
            assert f"{i}　{line}" in s["raw"]
        pre,post=[dict(x.split("=") for x in line.split()[1:]) for _,line in rows]
        assert s["a"]==post["a"].upper() and s["b"]==post["b"].upper()
        assert s["ack"].startswith("ack="+pre["ack"])
        if int(pre["mem"]):
            assert "0x"+pre["base"] in s["bus"] and pre["bus"].upper() in s["bus"]
            assert s["words"].count("ok")+s["words"].count("wrong")==int(pre["beat"])+int(pre["ack"])
            assert s["words"].count("wrong")==int(which and t==17)
            assert s["words"].count("wait")==1-int(pre["ack"])
        else:
            assert "空闲" in s["bus"] and s["words"]==["idle"]*4
        if int(post["ready"]) and t!=10:
            assert post["value"].upper() in s["cpu"]
        if int(pre["cpu"]):
            assert "0x"+pre["addr"] in s["cpu"]
        for label,key in [("命中 ","hits"),("未命中 ","misses"),("决定写回 ","wb")]:
            assert label+post[key] in s["cpu"]


SWEEP="""root=>{
  const q=s=>root.querySelector('#cachewb'+s)
  const results=[]
  for(let m=0;m<16;m++){
    for(let i=0;i<4;i++){
      const b=q('Mask'+i)
      if((b.getAttribute('aria-pressed')==='true')!==!!(m&(1<<i)))b.click()
    }
    results.push([q('Matrix').dataset.row,q('Lookup').textContent,q('Row').textContent,
      Array.from(q('Merge').querySelectorAll('b'),b=>b.textContent)])
  }
  return results
}"""


def check_sweep(rows):
    assert len(rows)==len(matrix.splitlines())==16
    for i,(n,summary,raw,tapes) in enumerate(rows):
        mask,old,new,cpu,a,b=matrix.splitlines()[i].upper().split()
        assert int(n)==i+1 and f"CPU 读 {cpu}" in summary and f"主存 A {a}" in summary and f"主存 B {b}" in summary
        assert raw.endswith('　'+matrix.splitlines()[i]) and ''.join(tapes)==old+new+cpu


def run(base):
    (normal_url, fault_url, matrix_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad, matrix_url:matrix}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "cachewb.js": HERE/"cachewb.js", "cachewb.css": HERE/"cachewb.css"}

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
        host = q("#cachewbLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#cachewbLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "0"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/cachewb", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("cachewb-" + name + ".png")))

        def tick(t,mode="normal"):
            assert host.get_attribute("data-tick")==str(t)
            assert host.get_attribute("data-mode")==mode

        for width in [1440,768,390,320]:
            pg.set_viewport_size({"width":width,"height":950})
            visit()
            fit()
            tick(0)
            assert q("#cachewbPrev").is_disabled()
            q("#cachewbNext").click()
            tick(1)
            q("#cachewbPrev").click()
            tick(0)
            check_samples([host.evaluate(COLLECT,t) for t in range(40)],0)
            assert q("#cachewbNext").is_disabled()
            q("#cachewbFault").click()
            tick(17,"fault")
            assert not q('[data-cw-tick="21"]').count()
            check_samples([host.evaluate(COLLECT,t) for t in range(18)],1)
            assert q("#cachewbNext").is_disabled()
            q("#cachewbDiff").click()
            tick(15,"fault")
            assert "0x30" in q("#cachewbExplain").text_content() and "ack=0" in q("#cachewbExplain").text_content()
            assert q("#cachewbHalt").is_hidden()
            assert q("#cachewbState").inner_text()=="错址未成交"
            fit()
            if width in (1440,390):
                grab("diff-"+str(width))
            q("#cachewbNormal").click()
            tick(15)
            assert "0x10" in q("#cachewbExplain").text_content()
            q('[data-cw-tick="38"]').click()
            tick(38)
            q("#cachewbFail").click()
            tick(17,"fault")
            assert q("#cachewbState").inner_text()=="错写已成交"
            assert "WRITEBACK_ADDRESS tick=17 expected=00000010 actual=00000030 data=11ad33ef" in q("#cachewbHalt").text_content()
            assert q("#cachewbMatrix").get_attribute("data-row")=="6"
            q('#cachewbMask0').click()
            assert "11AD3344" in q("#cachewbLookup").text_content()
            assert q("#cachewbMatrix").get_attribute("data-row")=="5"
            check_sweep(host.evaluate(SWEEP))
            tick(17,"fault")
            q("#cachewbReset").click()
            assert q("#cachewbMatrix").get_attribute("data-row")=="6"
            if width==390:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("failure-dark")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q("#cachewbLog summary").click()
            fit()
            q('#cachewbNormal').click()
            tick(17)
            q('#cachewbNext').click()
            tick(18)
            assert '11AD33EF' in q('#cachewbA').text_content()
            if LIVE:
                for lesson in lessons:
                    visit("lesson/"+lesson["id"])
                    q("#cachewbDiff").click()
                    tick(15,"fault")
                    fit()
                    answer=lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/cachewb"]').click()
                    wait("project/cachewb")
                q('a[href="#/debug/cachewb"]').first.click()
                q('#main[data-route="debug/cachewb"] .evidence').wait_for()
                assert not host.count() and q(".evidence code").all_text_contents()==case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip()==bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/cachewb"]').click()
                wait("project/cachewb")
            print(width,"PASS 40 + 18 clock edges and 16 measured masks", "integrated" if LIVE else "isolated",flush=True)

        if LIVE:
            assert {normal_url,fault_url,matrix_url,base+"/cachewb.js",base+"/cachewb.css"} <= seen
            stalled=[]
            pg.route(fault_url,lambda r:stalled.append(r),times=1)
            with pg.expect_request(fault_url):
                pg.goto(base+"/#/lesson/cache-lines")
            q('#main[data-route="lesson/cache-lines"] #cachewbLab[data-state=loading]').wait_for()
            visit("lesson/cache-victim")
            [old]=stalled
            old.fulfill(json={"text":"stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/cache-victim")
        else:
            pg.evaluate("window.remount()")
            wait("project/cachewb")
            pg.evaluate("window.restart({files:[]})")
            q("#cachewbLab[data-state=error]").wait_for()
        overrides.update({normal_url:good.replace("\n","\r\n"),fault_url:bad.rstrip("\n")})
        visit()
        pairs=corrupted()
        for i,(a,b,m) in enumerate(pairs):
            overrides.update({normal_url:a,fault_url:b,matrix_url:m})
            try:
                visit("lesson/cache-lines" if i%2 else "lesson/cache-victim","error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#cachewbNext").count()==0 and q("#cachewbLab [role=alert]").is_visible()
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

    with tempfile.TemporaryDirectory(prefix="ic-cachewb-ui-") as tmp:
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
