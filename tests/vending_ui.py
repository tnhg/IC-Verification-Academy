"""Vending machine timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/vending" if LIVE else HERE / "vending"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE / "output/playwright"
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("vending.log", "vending.fault.log")]
matrix = (LAB / "logs/sales.txt").read_text(encoding="utf8")
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/vending.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {vendingWidget} from './vending.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'vending',logKey:'normal',files:[{path:'logs/vending.fault.log',key:'fault'},{path:'logs/sales.txt',key:'matrix'}]}
window.restart=(override={})=>{a.innerHTML=vendingWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=vendingWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["vending-buttons", "vending-sale"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "vending"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/vending.fault.log"]
        [samples] = [f for f in project['files'] if f['path'] == 'logs/sales.txt']
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"],samples["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad, matrix]
        lessons = [r for c in data["chapters"] for r in c["lessons"] if r["id"] in ids]
        [case] = [r for r in data["faults"] if r["project"] == "vending"]
        assert case["key"] == fault["key"]
    else:
        paths = ["/normal", "/fault", "/matrix"]
        lessons = read(HERE / "lessons.json")
        case = read(HERE / "debug.json")
    meta = read(LAB / "source.json")
    assert sorted(r["id"] for r in lessons) == ids
    for row in lessons:
        assert row["project"] == "vending" and row["url"] == meta["repo"] + "/tree/" + meta["commit"]
    assert case["path"] == "labs/vending/logs/vending.fault.log" and case["answer"] == 2
    assert [original[1][i-1] for i in (51,52,54,56)] == case["lines"]
    assert original[0][171:173] == case["lines"][:2] and original[0][174] != case["lines"][2]
    return [base+path for path in paths], lessons, case


def corrupted():
    cases = [("",bad,matrix),(good,"",matrix),(bad,good,matrix),(good,good,matrix),(good,bad,"")]
    for i, tests in enumerate((
        [("TRACE tick=0","TRACE tick=2"),("raw1=1","raw1=0"),("p50=1","p50=0"),
         ("$ make sim","$ true"),("ALL TESTS PASSED","ALL TESTS SKIPPED"),
         ("masks=4096","masks=4095"),("TRACE tick=15 ","TRACE tick=14 "),
         ("tick=12 p1=0","tick=12 p1=1"),("pc=1","pc=0"),("stock=4","stock=5"),
         ("AFTER tick=23","AFTER tick=22"),("266000","267000"),("PASS vending |","FAIL vending |")],
        [("42d8df2d","00000000"),("balance <= price","balance < price"),("low=1","low=0"),
         ("EXIT 0\n\n$ vvp","EXIT 1\n\n$ vvp"), ("$ vvp -N","$ vvp -B"),
         ("balance=50","balance=49"),("dispense=0","dispense=1"),("valid=0","valid=1"),
         ("FATAL: timeline","TRACE tick=23\nFATAL: timeline"),
         ("FATAL: timeline",""), ("236000","246000"), ("EXIT 1","EXIT 0"),("DETECTED vending |","PASS vending |")],
        [("0 0 50 5","0 0 50 4"),("0 1 50 5","0 0 50 5"),
         ("65550 65535","65550 65550"),("65485","65500"),("00085","00084")]
    )):
        for old,new in tests:
            three=[good,bad,matrix]
            assert old in three[i],old
            three[i]=three[i].replace(old,new,1)
            cases.append(tuple(three))
    return cases


COLLECT="""(root,k)=>{
  const q=s=>root.querySelector(s)
  const range=q('#vendingRange')
  range.value=String(k)
  range.dispatchEvent(new Event('input',{bubbles:true}))
  const read=s=>q('#vending'+s).textContent
  return {
    tick:root.dataset.tick,mode:root.dataset.mode,balance:read('Balance'),stock:read('Stock'),change:read('Change'),
    status:read('Status'),halted:!q('#vendingHalt').hidden,
    values:Array.from(q('#vendingWaves').querySelectorAll('b'),e=>e.textContent),
    raw:Array.from(root.querySelectorAll('.vmRaw code'),e=>e.textContent)
  }
}"""


def check_samples(samples,which):
    expected=original[which]
    assert len(samples)==(23 if which else 26)
    for t,s in enumerate(samples):
        assert s["tick"]==str(t) and s["mode"]==("fault" if which else "normal")
        assert s["halted"]==(which==1 and t==22)
        rows=[(i,line) for i,line in enumerate(expected,1) if line.startswith((f'TRACE tick={t} ',f'AFTER tick={t} '))]
        assert len(s["raw"])==(4 if t<=22 else 2)
        for i,line in rows:
            assert f"{i}　{line}" in s["raw"]
        pre,post=[dict(x.split("=") for x in line.split()[1:]) for _,line in rows]
        assert s["balance"]==post["balance"] and s["stock"]==post["stock"]
        assert s["change"]==(post["change"] if post["valid"]=="1" else "—")
        assert s["values"]==[pre["raw1"],pre["raw50"],post["p50"],pre["confirm"],post["pc"]]
        for label,key in [("不足 ","low"),("出货 ","dispense"),("扣减 ","decr"),("valid=","valid")]:
            assert label+post[key] in s["status"]


SWEEP="""root=>{
  const q=s=>root.querySelector('#vending'+s)
  const results=[]
  const choose=(id,value)=>{
    const e=q(id)
    e.value=String(value)
    e.dispatchEvent(new Event('change',{bubbles:true}))
  }
  for(let item=0;item<16;item++){
    choose('Item',item)
    for(let i=0;i<8;i++){
      choose('Sale',i)
      results.push([q('Matrix').dataset.row,q('Lookup').textContent,q('Row').textContent,
         q('Formula').textContent,q('Coins').textContent,q('Clamp').hidden])
    }
  }
  return results
}"""


def check_sweep(rows):
    assert len(rows)==len(matrix.splitlines())==128
    for i,(n,summary,raw,formula,coins,hidden) in enumerate(rows):
        item,j,price,before,extra,amount,code,after,held,valid,due,c50,c10,c5,c1,bcd=matrix.splitlines()[i].split()
        assert int(n)==i+1 and f"库存 {before} → {after}" in summary and f"valid={valid}" in summary
        assert raw.endswith('　'+matrix.splitlines()[i])
        assert f"新投 {extra} → 余额 {amount} · 售价 {price}" in formula and hidden==(int(extra)<65536)
        assert (f"找零 {due}",f"留存 {held}",f"退款 {due}")[int(code)] in summary
        if int(valid):
            for d,c in ((50,c50),(10,c10),(5,c5),(1,c1)):
                assert f"{d} × {c}" in coins


def run(base):
    (normal_url, fault_url, matrix_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad, matrix_url:matrix}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "vending.js": HERE/"vending.js", "vending.css": HERE/"vending.css"}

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
        host = q("#vendingLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#vendingLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "0"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/vending", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("vending-" + name + ".png")))

        def tick(t,mode="normal"):
            assert host.get_attribute("data-tick")==str(t)
            assert host.get_attribute("data-mode")==mode

        for width in [1440,768,390,320]:
            pg.set_viewport_size({"width":width,"height":950})
            visit()
            fit()
            tick(0)
            assert q("#vendingPrev").is_disabled()
            q("#vendingNext").click()
            tick(1)
            q("#vendingPrev").click()
            tick(0)
            check_samples([host.evaluate(COLLECT,t) for t in range(26)],0)
            assert q("#vendingNext").is_disabled()
            q("#vendingFault").click()
            tick(22,"fault")
            assert not q('[data-vm-tick="23"]').count()
            check_samples([host.evaluate(COLLECT,t) for t in range(23)],1)
            assert q("#vendingNext").is_disabled()
            q("#vendingDiff").click()
            tick(21,"fault")
            assert "low=1" in q("#vendingExplain").text_content()
            assert q("#vendingHalt").is_hidden()
            fit()
            if width in (1440,390):
                grab("diff-"+str(width))
            q("#vendingNormal").click()
            tick(21)
            assert "low=0" in q("#vendingExplain").text_content()
            q('[data-vm-tick="11"]').click()
            tick(11)
            q("#vendingFail").click()
            tick(22,"fault")
            assert "DISPENSE_MISSING tick=22 expected=1 actual=0 balance=50 price=50" in q("#vendingHalt").text_content()
            assert q("#vendingMatrix").get_attribute("data-row")=="1"
            q('#vendingNextSale').click()
            assert "找零 0" in q("#vendingLookup").text_content()
            assert q("#vendingMatrix").get_attribute("data-row")=="2"
            check_sweep(host.evaluate(SWEEP))
            tick(22,"fault")
            q("#vendingReset").click()
            assert q("#vendingMatrix").get_attribute("data-row")=="1"
            if width==390:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("failure-dark")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q("#vendingLog summary").click()
            fit()
            q('#vendingNormal').click()
            tick(22)
            q('#vendingNext').click()
            tick(23)
            assert 'valid=1' in q('#vendingStatus').text_content()
            if LIVE:
                for lesson in lessons:
                    visit("lesson/"+lesson["id"])
                    q("#vendingDiff").click()
                    tick(21,"fault")
                    fit()
                    answer=lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/vending"]').click()
                    wait("project/vending")
                q('a[href="#/debug/vending"]').first.click()
                q('#main[data-route="debug/vending"] .evidence').wait_for()
                assert not host.count() and q(".evidence code").all_text_contents()==case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip()==bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/vending"]').click()
                wait("project/vending")
            print(width,"PASS 26 + 23 clock edges and 128 transactions", "integrated" if LIVE else "isolated",flush=True)

        if LIVE:
            assert {normal_url,fault_url,matrix_url,base+"/vending.js",base+"/vending.css"} <= seen
            stalled=[]
            pg.route(fault_url,lambda r:stalled.append(r),times=1)
            with pg.expect_request(fault_url):
                pg.goto(base+"/#/lesson/vending-buttons")
            q('#main[data-route="lesson/vending-buttons"] #vendingLab[data-state=loading]').wait_for()
            visit("lesson/vending-sale")
            [old]=stalled
            old.fulfill(json={"text":"stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/vending-sale")
        else:
            pg.evaluate("window.remount()")
            wait("project/vending")
            pg.evaluate("window.restart({files:[]})")
            q("#vendingLab[data-state=error]").wait_for()
        overrides.update({normal_url:good.replace("\n","\r\n"),fault_url:bad.rstrip("\n")})
        visit()
        pairs=corrupted()
        for i,(a,b,m) in enumerate(pairs):
            overrides.update({normal_url:a,fault_url:b,matrix_url:m})
            try:
                visit("lesson/vending-buttons" if i%2 else "lesson/vending-sale","error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#vendingNext").count()==0 and q("#vendingLab [role=alert]").is_visible()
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

    with tempfile.TemporaryDirectory(prefix="ic-vending-ui-") as tmp:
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
