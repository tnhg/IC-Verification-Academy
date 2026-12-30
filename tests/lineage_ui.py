"""Exercise the archived timer request and independent APB trace, never run a tool.
Uses an isolated CourseServer. In staging pass --live to test the integrated site.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "server.py").is_file())
STAGE = HERE.parent != ROOT
LIVE = not STAGE or "--live" in sys.argv
SHOTS = HERE.parent if STAGE else ROOT / "output/playwright"
sys.path.insert(0, str(ROOT))

import server
from labs.constraints.run import archive

HTML = b"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/lineage.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module" src="/mock.js"></script></html>"""
JS = b"""import {lineageWidget} from '/lineage.js'
import icons from '/icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await (await fetch('/api/text/'+key)).json()).text
const link=(path,label)=>'<a href="#/'+path+'">'+label+'</a>'
const project=(await (await fetch('/api/library')).json()).projects.find(p=>p.id==='apbtimer')
const draw=()=>{document.querySelector('.article').innerHTML=lineageWidget(project,{text,esc,ic,link})}
window.addEventListener('hashchange',draw)
draw()
"""
POST = "/api/constraints/archive"
PATHS = ("lesson/sv-funnel", "lesson/sv-implication", "project/apbtimer")
REQ = {"id":"timer-mask", "kind":"reference"}


class StagingServer(server.App):
    def do_POST(self):
        if self.path == POST:
            return super().do_POST()
        self.reply({"error":"archived evidence only"},405)

    def do_GET(self):
        if not LIVE:
            if self.path == "/":
                return self.reply(HTML, mime="text/html")
            if self.path == "/mock.js":
                return self.reply(JS, mime="text/javascript")
            if self.path in ("/lineage.js","/lineage.css"):
                path = HERE.parent / "web" / self.path[1:]
                return self.reply(path.read_bytes(), mime="text/css" if path.suffix==".css" else "text/javascript")
        return super().do_GET()

    def log_message(self, fmt, *args):
        if len(args)>1 and str(args[1]).startswith(("4","5")):
            super().log_message(fmt,*args)


def evidence():
    db, files = server.library()
    [project] = [r for r in db["projects"] if r["id"]=="apbtimer"]
    selected = [project["logKey"]] + [next(s["key"] for s in project["files"] if s["path"]==name)
              for name in ("timeline.sv", "vendor/apbtimer/rtl/soc_top.sv")]
    sources = {"/api/text/"+k:files[k].read_text(encoding="utf8") for k in selected}
    api = archive(REQ)
    lab = ROOT / "labs/constraints"
    manifest=json.loads((lab / "evidence.json").read_text(encoding="utf8"))
    reference="timer-mask-reference.log"
    assert api["log"] == (lab / "logs" / reference).read_text(encoding="utf8")
    assert hashlib.sha256(api["log"].encode()).hexdigest()==manifest[reference]
    assert hashlib.sha256(api["source"].encode()).hexdigest()==api["sha"]
    assert api["target"] == api["allowed"] and len(api["target"])==21
    assert 31 in api["after"] and len(api["after"])==14 and api["supplement"]==0
    assert len(api["seen"])==6 and len(api["draws"])==16
    log,bench,rtl = (s.splitlines() for s in sources.values())
    assert "offer(0, 8, 15)" in bench[43] and "offer(0, 5, 15)" in bench[45]
    assert "timer_sel && commit && offset == 0" in rtl[88]
    rows = []
    for n,line in enumerate(log,1):
        if not line.startswith("TRACE ") or " sel=1 " not in line:
            continue
        data=dict(token.split("=") for token in line.split()[1:])
        tick=int(data["tick"])
        pins=[data[k] for k in ("sel","en","ready")]
        ident=(int(data["addr"],16)-0x40001000)//4
        key=(ident<<5)+(int(data["wr"])<<4)+int(data["strb"],16)
        hit=pins==["1","1","1"]
        assert data["commit"]==str(int(hit)) and key in api["allowed"]
        rows.append((tick,pins,key,hit,n))
    assert [row[0] for row in rows]==[3,4,8,9,13,14,21,22,27,28]
    assert [key for _,_,key,hit,_ in rows if hit]==[31,81,31,113,113]
    return api, sources, rows


def exercise(base):
    api,sources,rows=evidence()
    apb,bench,rtl = (s.splitlines() for s in sources.values())
    errors,requests,overrides=[],[],{}

    def guard(route):
        req=route.request
        path=req.url.removeprefix(base)
        if not path.startswith("/") or not (req.method=="GET" or
                req.method=="POST" and path==POST and req.post_data_json==REQ):
            errors.append((req.method,req.url))
            return route.abort()
        requests.append(path)
        if path in overrides:
            return route.fulfill(json=overrides[path])
        route.continue_()

    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome")
        pg=browser.new_page()
        pg.set_default_timeout(7500)
        pg.route("**/*",guard)
        pg.on("pageerror",lambda error: errors.append(str(error)))
        pg.on("response",lambda r: errors.append((r.status,r.url)) if r.status>=400 else None)
        host=pg.locator("#lineageLab")
        q=host.locator

        def source_check(selector,files):
            blocks=q(selector+" .lnFile code").all_text_contents()
            assert len(blocks)==len(files)
            for block,lines in zip(blocks,files):
                for line in block.splitlines():
                    n,expected=line.split("  ",1)
                    assert lines[int(n)-1].strip()==expected, (n,expected)

        def fit():
            assert pg.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            off=host.evaluate("""el=>[...el.querySelectorAll('*')].filter(
               n=>n.clientWidth && n.scrollWidth>n.clientWidth+2).map(
               n=>[n.className,n.tagName,n.scrollWidth,n.clientWidth])""")
            assert not off,off

        def visit(path, wait="ready"):
            url=base+"/#/"+path
            count=requests.count(POST)
            if pg.url==url:
                pg.reload()
            else:
                pg.goto(url)
            route=f'#main[data-route="{path}"] ' if LIVE else ''
            pg.locator(route+"#lineageLab[data-state=idle]").wait_for()
            assert host.count()==1 and not host.evaluate("el=>el.open")
            assert requests.count(POST)==count
            q(":scope>summary").click()
            pg.locator(f"#lineageLab[data-state={wait}]").wait_for()
            if wait=="ready":
                assert host.evaluate("el=>getComputedStyle(el).containerType")=="inline-size"
                assert host.get_attribute("data-tick")=="3"
                assert requests.count(POST)==count+1
            if wait=="error":
                assert q("[role=alert]").is_visible() and not q("#lineageTick").count()

        def choose(label):
            q(f'[data-lineage-choice="{label}"]').click()

        def check(path,w):
            pg.set_viewport_size({"width":w,"height":880})
            visit(path)
            pg.evaluate("isDark=>document.documentElement.classList.toggle('dark',isDark)",w==320)
            assert q(".lnMeter").first.locator("b").all_text_contents()==["21","21","6","7"]
            assert q(".lnKeys span").all_text_contents()==[str(d["key"]) for d in api["draws"]]
            assert q(".lnFoot a").first.get_attribute("href")=="#/constraints/timer-mask"
            assert q(".lnFoot a").last.get_attribute("href")=="#/lesson/timer-reload"
            q("#lineageWhatIf").check()
            assert "20/21" in q("#lineagePlan").inner_text() and "误排" in q("#lineagePlan").inner_text()
            n=requests.count(POST)
            q(":scope>summary").click()
            q(":scope>summary").click()
            assert q("#lineageWhatIf").is_checked() and requests.count(POST)==n
            q("#lineageWhatIf").uncheck()
            assert "21/21" in q("#lineagePlan").inner_text()
            q("#lineageArchive>summary").click()
            source_check("#lineageArchive",[api["log"].splitlines(),api["source"].splitlines()])
            fit()
            q("#lineageArchive>summary").click()
            assert q("#lineagePrev").is_disabled()
            q("#lineageNext").click()
            assert host.get_attribute("data-tick")=="4"
            q("#lineagePrev").click()
            q("#lineageLog>summary").click()
            writes=[]
            for tick,pins,key,hit,n in rows:
                if tick in {3,4,13,14}:
                    q(f'[data-lineage-tick="{tick}"]').click()
                else:
                    q("#lineageTick").select_option(str(tick))
                assert host.get_attribute("data-tick")==str(tick)
                assert q(".lnPins b").all_text_contents()==pins
                assert "编号 "+str(key) in q("#lineagePins").inner_text()
                assert q("#lineageRaw code").inner_text()==f"{n}  {apb[n-1]}"
                assert host.get_attribute("data-result")=="open"
                choose("wait")
                assert host.get_attribute("data-result")=="wrong"
                assert "不算等待" in q("#lineageFeedback").inner_text()
                choose("transfer" if hit else "setup")
                assert host.get_attribute("data-result")=="right"
                if hit:
                    writes.append(key)
                message=q("#lineageFeedback").inner_text()
                assert f"共成交 {len(writes)} 笔，命中 {len(set(writes))}/21 格" in message
                assert f"编号 {key} 成交 {writes.count(key)} 次" in message
                source_check("#lineageLog",[apb,bench,rtl])
                fit()
            assert q("#lineageNext").is_disabled()
            q("#lineageLog>summary").click()
            q("#lineageSummary>summary").click()
            assert "31、81、31、113、113" in q("#lineageSummary").inner_text()
            q('[data-summary-tick="14"]').click()
            choose("transfer")
            assert "重复写入" in q("#lineageFeedback").inner_text()
            fit()
            q("#lineageSummary>summary").click()
            SHOTS.mkdir(parents=True,exist_ok=True)
            host.screenshot(path=str(SHOTS/f"lineage-{w}.png"))
            print("PASS",path,w,"counting, plan, source lines and both independent logs")

        for path,w in zip(PATHS,(360,320,1440)):
            check(path,w)
        assert set(sources).issubset(requests)
        assert "/lineage.js" in requests and "/lineage.css" in requests
        bad=[
            (POST,dict(api,mode="starter")),(POST,dict(api,seed=1)),
            (POST,dict(api,log=api["log"].replace("DRAW n=1 key=32","DRAW n=1 key=31"))),
            (POST,dict(api,source=api["source"].replace("i<=16","i<=15"))),
            (POST,dict(api,target=api["target"][:-1])),(POST,dict(api,after=[])),
            (POST,dict(api,draws=[])),(POST,dict(api,supplement=31)),
            (POST,dict(api,sha="0"*64)),(POST,{})
        ]
        for url,s in sources.items():
            bad.append((url,dict(text=s[:-2])))
        for url,s in bad:
            overrides[url]=s
            visit(PATHS[0],"error")
            overrides.clear()
        overrides.update({k:{"text":s.replace("\n","\r\n")} for k,s in sources.items()})
        visit(PATHS[0])
        overrides.clear()
        stalled=[]
        pg.route(base+POST,lambda r:stalled.append(r),times=1)
        with pg.expect_request(base+POST):
            visit(PATHS[1],"loading")
        visit(PATHS[0])
        [old]=stalled
        old.fulfill(json={})
        pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        assert host.get_attribute("data-state")=="ready"
        assert not errors,errors
        print("PASS",len(bad),"invalid evidence pairs rejected, stale reply ignored, no simulation")
        browser.close()


def main():
    with tempfile.TemporaryDirectory(prefix="ic-lineage-ui-") as tmp:
        with server.make_server(0,Path(tmp)) as httpd:
            httpd.RequestHandlerClass=StagingServer
            thread = threading.Thread(target=httpd.serve_forever,daemon=True)
            thread.start()
            try:
                exercise(f"http://127.0.0.1:{httpd.server_port}")
            finally:
                httpd.shutdown()
                thread.join(5)


if __name__=="__main__":
    main()
