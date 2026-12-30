"""UART vote timeline checks. Run from tests/ against a disposable CourseServer.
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
LAB = ROOT / "labs/uartvote" if LIVE else HERE / "uartvote"
WEB = ROOT / "web"
SHOTS = ROOT / "output/playwright" if HERE.name == "tests" else HERE / "output/playwright"
good, bad = [(LAB / "logs" / name).read_text(encoding="utf8") for name in ("uartvote.log", "uartvote.fault.log")]
matrix = (LAB / "logs/samples.txt").read_text(encoding="utf8")
original = good.splitlines(), bad.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/uartvote.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {uartvoteWidget} from './uartvote.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'uartvote',logKey:'normal',files:[{path:'logs/uartvote.fault.log',key:'fault'},{path:'logs/samples.txt',key:'matrix'}]}
window.restart=(override={})=>{a.innerHTML=uartvoteWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=uartvoteWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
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

    ids = ["uart-bits", "uart-noise"]
    if LIVE:
        data = get("/api/library")
        [project] = [r for r in data["projects"] if r["id"] == "uartvote"]
        [fault] = [f for f in project["files"] if f["path"] == "logs/uartvote.fault.log"]
        [samples] = [f for f in project['files'] if f['path'] == 'logs/samples.txt']
        paths = ["/api/text/" + key for key in [project["logKey"], fault["key"],samples["key"]]]
        assert [get(path)["text"] for path in paths] == [good, bad, matrix]
        lessons = [r for c in data["chapters"] for r in c["lessons"] if r["id"] in ids]
        [case] = [r for r in data["faults"] if r["project"] == "uartvote"]
        assert case["key"] == fault["key"]
    else:
        paths = ["/normal", "/fault", "/matrix"]
        lessons = read(HERE / "lessons.json")
        case = read(HERE / "debug.json")
    meta = read(LAB / "source.json")
    assert sorted(r["id"] for r in lessons) == ids
    for row in lessons:
        assert row["project"] == "uartvote" and row["url"] == meta["repo"] + "/tree/" + meta["commit"]
    assert case["path"] == "labs/uartvote/logs/uartvote.fault.log" and case["answer"] == 2
    assert [original[1][i-1] for i in (33,34,35,66)] == case["lines"]
    assert original[0][222:224] == case["lines"][:2] and original[0][224] != case["lines"][2]
    return [base+path for path in paths], lessons, case


def corrupted():
    cases = [("",bad,matrix),(good,"",matrix),(bad,good,matrix),(good,good,matrix),(good,bad,"")]
    for i, tests in enumerate((
        [("SAMPLE tick=0","SAMPLE tick=2"), ("cycle=32 os=7","cycle=31 os=7"),("shift=60","shift=e0"),
         ("wire=0 synced=1","wire=0 synced=0"),("cycle=290","cycle=292"), ("PULSE ",""),
         ("samples=010 vote=0","samples=010 vote=1"), ("acc=1","acc=0"), ("vote=0 noisy=1","vote=0 noisy=0"),
         ("data=96 noise=1","data=00 noise=0"), ("par=0 valid=1","par=0 valid=0"), ("READ cycle=684","READ cycle=686"),
         ("6876000","6875000"), ("PASS uartvote |","FAIL uartvote |")],
        [("991fd7c527","0000000000"),("middle sample only","majority"),
         ("EXIT 0\n\n$ vvp","EXIT 1\n\n$ vvp"), ("$ vvp -N","$ vvp -B"),
         ("samples=010 vote=1","samples=010 vote=0"), ("error=1","error=0"),
         ("FATAL: timeline","READ cycle=684 rd=1 valid=0 busy=0\nFATAL: timeline"),
         ("FATAL: timeline",""), ("6836000","6837000"), ("EXIT 1","EXIT 0"),("DETECTED uartvote |","PASS uartvote |")],
        [("16 96 4 010 96","16 96 4 010 9e"),("8 96 1 000","16 96 1 000"),
         ("8 96 1 001","8 96 1 000"), ("4f 10 111","4f 10 011")]
    )):
        for old,new in tests:
            three=[good,bad,matrix]
            assert old in three[i]
            three[i]=three[i].replace(old,new,1)
            cases.append(tuple(three))
    return cases


COLLECT="""(root,k)=>{
  root.querySelector('[data-uart-tick="'+k+'"]').click()
  const read=s=>root.querySelector(s).textContent
  const list=s=>Array.from(root.querySelectorAll(s),el=>el.textContent)
  return {
    tick:root.dataset.tick, mode:root.dataset.mode, symbols:list('.uvStrip b'),
    samples:list('#uartvoteSamples b'), bits:list('.uvBits b'), reg:read('#uartvoteRegister'),
    verdict:read('#uartvoteVerdict'), output:read('#uartvotePublished'), raw:list('.uvRaw code'),
    halted:!root.querySelector('#uartvoteHalt').hidden
  }
}"""


def check_samples(samples,which):
    expected=original[which]
    assert len(samples)==11
    for t,s in enumerate(samples):
        assert s["tick"]==str(t) and s["mode"]==("fault" if which else "normal")
        assert s["halted"]==(which==1 and t==10)
        rows=[(i,line) for i,line in enumerate(expected,1) if re.search(rf"\btick={t} ",line)]
        for i,line in rows:
            assert f"{i}　{line}" in s["raw"]
        obs=[dict(x.split("=") for x in line.split()[1:]) for i,line in rows if line.startswith("SAMPLE ")]
        assert len(obs)==3
        assert s["samples"]==[r[k] for k in ("os","cycle","wire","synced") for r in obs]
        [vote]=[dict(x.split("=") for x in line.split()[1:]) for _,line in rows if line.startswith("DECIDE ")]
        assert vote["vote"]==s["symbols"][t] and vote["samples"]+" → 判为 "+vote["vote"] in s["verdict"]
        [post]=[dict(x.split("=") for x in line.split()[1:]) for _,line in rows if line.startswith("AFTER ")]
        assert post["shift"].upper() in s["reg"] and "acc "+post["acc"] in s["reg"]
        assert "".join(s["bits"])==f"{int(post['shift'],16):08b}"
        assert "valid "+post["valid"] in s["output"]
        if t==10:
            assert "数据 "+post["data"].upper() in s["output"]
            assert "校验错 "+post["error"] in s["output"] and "噪声 "+post["noise"] in s["output"]


SWEEP="""root=>{
  const choice=(id,value)=>{
    const e=root.querySelector('#uartvote'+id)
    e.value=value
    e.dispatchEvent(new Event('change',{bubbles:true}))
  }
  const results=[]
  for(const os of ['8','16']){
    choice('Os',os)
    for(const byte of ['96','4f']){
      choice('Byte',byte)
      for(let t=1;t<=10;t++){
        choice('Slot',String(t))
        for(let m=0;m<8;m++){
          const mask=m.toString(2).padStart(3,'0')
          root.querySelectorAll('[data-vote-bit]').forEach((button,i)=>{
            if(button.querySelector('b').textContent!==mask[i])button.click()
          })
          results.push([root.querySelector('#uartvoteMatrix').dataset.row,root.querySelector('#uartvoteLookup').textContent])
        }
      }
    }
  }
  return results
}"""


def check_sweep(rows):
    assert len(rows)==len(matrix.splitlines())==320
    for i,(n,summary) in enumerate(rows):
        _,_,_,tri,word,noise,error,frame=matrix.splitlines()[i].split()
        assert int(n)==i+1 and f"收到 {word.upper()}" in summary and f"噪声 {noise}" in summary
        assert f"校验错 {error}" in summary and f"停止位错 {frame}" in summary
        assert f"取 {sorted(tri)[1]}" in summary


def run(base):
    (normal_url, fault_url, matrix_url), lessons, case = evidence(base)
    paths = {normal_url: good, fault_url: bad, matrix_url:matrix}
    overrides, errors, seen = {}, [], set()
    files = {"styles.css": WEB/"styles.css", "icons.js": WEB/"icons.js",
             "uartvote.js": HERE/"uartvote.js", "uartvote.css": HERE/"uartvote.css"}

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
        host = q("#uartvoteLab")

        def wait(path, state="ready"):
            selector = f'#main[data-route="{path}"] ' if LIVE else ""
            q(selector + f'#uartvoteLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "0"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/uartvote", state="ready"):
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
            host.screenshot(path=str(SHOTS / ("uartvote-" + name + ".png")))

        def tick(t,mode="normal"):
            assert host.get_attribute("data-tick")==str(t)
            assert host.get_attribute("data-mode")==mode

        for width in [1440,768,390,320]:
            pg.set_viewport_size({"width":width,"height":950})
            visit()
            fit()
            tick(0)
            assert q("#uartvotePrev").is_disabled()
            q("#uartvoteNext").click()
            tick(1)
            q("#uartvotePrev").click()
            tick(0)
            check_samples([host.evaluate(COLLECT,t) for t in range(11)],0)
            q("#uartvoteFault").click()
            tick(10,"fault")
            check_samples([host.evaluate(COLLECT,t) for t in range(11)],1)
            assert q("#uartvoteNext").is_disabled()
            q("#uartvoteDiff").click()
            tick(4,"fault")
            assert "010" in q("#uartvoteVerdict").text_content()
            assert q("#uartvoteCompare b").all_text_contents()==["60","E0"]
            assert q("#uartvoteHalt").is_hidden()
            fit()
            if width in (1440,390):
                grab("vote-"+str(width))
            q("#uartvoteNormal").click()
            tick(4)
            assert "判为 0" in q("#uartvoteVerdict").text_content()
            q("#uartvoteFail").click()
            tick(10,"fault")
            assert q("#uartvoteCompare b").all_text_contents()==["96","9E"]
            assert "WORD_MISMATCH" in q("#uartvoteHalt").text_content()
            assert q("#uartvoteMatrix").get_attribute("data-row")=="187"
            q('[data-vote-bit="2"]').click()
            assert "收到 9E" in q("#uartvoteLookup").text_content()
            assert q("#uartvoteMatrix").get_attribute("data-row")=="188"
            check_sweep(host.evaluate(SWEEP))
            tick(10,"fault")
            q("#uartvoteReset").click()
            assert "收到 96" in q("#uartvoteLookup").text_content()
            assert q("#uartvoteMatrix").get_attribute("data-row")=="187"
            if width==390:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("failure-dark")
                pg.evaluate("document.documentElement.classList.remove('dark')")
            q("#uartvoteLog summary").click()
            fit()
            if LIVE:
                for lesson in lessons:
                    visit("lesson/"+lesson["id"])
                    q("#uartvoteDiff").click()
                    tick(4,"fault")
                    fit()
                    answer=lesson["quiz"]["answer"]
                    q(f'#quiz [data-action="answer:{answer}"]').click()
                    q('#quiz .feedback.right a[href="#/project/uartvote"]').click()
                    wait("project/uartvote")
                q('a[href="#/debug/uartvote"]').first.click()
                q('#main[data-route="debug/uartvote"] .evidence').wait_for()
                assert not host.count() and q(".evidence code").all_text_contents()==case["lines"]
                q('[data-action="evidence:3"]').click()
                q("#finding .bad").wait_for()
                q('[data-action="evidence:2"]').click()
                q("#finding .right").wait_for()
                q('[data-action="debugLog"]').click()
                q("#dialog .log").wait_for()
                assert q("#dialog .log").text_content().strip()==bad.strip()
                pg.keyboard.press("Escape")
                q('#finding a[href="#/project/uartvote"]').click()
                wait("project/uartvote")
            print(width,"PASS 11 x 2 symbols and 320 measured sample combinations", "integrated" if LIVE else "isolated",flush=True)

        if LIVE:
            assert {normal_url,fault_url,matrix_url,base+"/uartvote.js",base+"/uartvote.css"} <= seen
            stalled=[]
            pg.route(fault_url,lambda r:stalled.append(r),times=1)
            with pg.expect_request(fault_url):
                pg.goto(base+"/#/lesson/uart-bits")
            q('#main[data-route="lesson/uart-bits"] #uartvoteLab[data-state=loading]').wait_for()
            visit("lesson/uart-noise")
            [old]=stalled
            old.fulfill(json={"text":"stale"})
            pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait("lesson/uart-noise")
        else:
            pg.evaluate("window.remount()")
            wait("project/uartvote")
            pg.evaluate("window.restart({files:[]})")
            q("#uartvoteLab[data-state=error]").wait_for()
        overrides.update({normal_url:good.replace("\n","\r\n"),fault_url:bad.rstrip("\n")})
        visit()
        pairs=corrupted()
        for i,(a,b,m) in enumerate(pairs):
            overrides.update({normal_url:a,fault_url:b,matrix_url:m})
            try:
                visit("lesson/uart-bits" if i%2 else "lesson/uart-noise","error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#uartvoteNext").count()==0 and q("#uartvoteLab [role=alert]").is_visible()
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

    with tempfile.TemporaryDirectory(prefix="ic-uartvote-ui-") as tmp:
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
