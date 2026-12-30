"""Browser regression for the SECDED maintenance adapter. Uses a disposable read-only server."""
import argparse
from contextlib import contextmanager
import json
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

sys.dont_write_bytecode=True
ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").exists())
LAB=ROOT/"research/round25/scrub"
ROUTE="lesson/secded-scrub"


@contextmanager
def service(port):
    if port:
        yield "http://127.0.0.1:"+str(port)
        return
    sys.path.insert(0,str(ROOT))
    import server
    class ReadOnly(server.App):
        def do_POST(self):
            self.reply({"error":"GET only in this test"},405)

        def log_message(self,fmt,*params):
            pass
    with tempfile.TemporaryDirectory(prefix="ic-scrub-ui-") as cache:
        with server.make_server(0,Path(cache)) as httpd:
            httpd.RequestHandlerClass=ReadOnly
            thread=threading.Thread(target=httpd.serve_forever,daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{httpd.server_port}"
            finally:
                httpd.shutdown()
                thread.join(5)


def get(url):
    with urlopen(url,timeout=30) as resp:
        return json.load(resp)


def load(page,base,path,fail=False):
    url=base+"/#/"+path
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    state="error" if fail else "ready"
    page.locator(f'#main[data-route="{path}"] #scrubLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#scrubLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#scrubLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 && !e.closest('pre')
       && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def digest(data):
    return sha256(data).hexdigest()


def unpack(path):
    stamps=json.loads((LAB/"evidence.json").read_text("utf8"))["files"]
    raw=(LAB/path).read_bytes()
    assert digest(raw)==stamps[path],path
    return raw


MODES={"normal":(0,None,41),"blind":(7,8,9),"stale":(27,28,29),"steal":(34,34,35)}
FILES={**{k:"logs/"+k+".log" for k in MODES},"controller":"controller.sv","tb":"tb.sv","readme":"README.md"}


def data(base):
    db=get(base+"/api/library")["scrub"]
    urls={k:base+"/api/text/"+db[k+"Key"] for k in FILES}
    assert len(set(urls.values()))==len(FILES)
    logs={k:unpack(path).decode() for k,path in FILES.items()}
    assert {k:get(url)["text"] for k,url in urls.items()}==logs
    traces={}
    for mode,(first,illegal,last) in MODES.items():
        lines=logs[mode].splitlines()
        rows=[]
        for i,line in enumerate(lines):
            if not line.startswith("TRACE "):
                continue
            t=len(rows)
            item=dict(pair.split("=") for pair in line.split()[1:])
            assert int(item["tick"])==t and int(item["ns"])==16+t*10
            assert lines[i+1].startswith("ILLEGAL ")==(illegal==t)
            assert lines[i+1].startswith("FATAL:")==bool(mode!="normal" and t==last)
            count=2 if t==illegal else 4 if t==last else 1
            item["excerpt"]=mode+".log\n"+"\n".join(f"{j+1}   "+lines[j] for j in range(i,i+count))
            rows.append(item)
        assert len(rows)==last+1
        traces[mode]=rows
        if mode!="normal":
            delta=next(i for i,r in enumerate(rows) if any(r[k]!=traces["normal"][i][k] for k in r if k!="excerpt"))
            assert delta==first and rows[illegal]["wb"]=="1" and rows[last]["valid"]=="1"
            assert (rows[last]["data"]==rows[last]["want"])==(mode=="blind")
            assert (rows[last]["unc"]==rows[last]["wu"])==(mode!="blind")
    return urls,logs,traces


def values(r):
    return [r["pre"]+" → "+r["pending"],"已入队" if r["add"]=="1" else "未入队",
            (("维护" if r["wb"]=="1" else "业务")+" · 地址 "+r["wa"]) if r["write"]=="1" else "空闲",
            r["wd"].upper() if r["write"]=="1" else "—",r["raw"].upper(),
            r["data"].upper() if r["valid"]=="1" else "无新结果",
            r["corr"]+" / "+r["unc"] if r["valid"]=="1" else "—"]


def test(page,base,shots):
    urls,logs,traces=data(base)
    load(page,base,ROUTE)
    node=lambda name:page.locator("#scrub"+name)
    box=node("Lab")
    assert page.locator("#secdedLab").count()==0

    def check(mode,t):
        first,illegal,last=MODES[mode]
        fault=mode!="normal"
        expect(box).to_have_attribute("data-mode",mode)
        expect(box).to_have_attribute("data-tick",str(t))
        assert node("Range").input_value()==str(t)
        assert node("Range").get_attribute("max")==str(last)
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==last)
        assert node("GoodJumps").is_visible()!=fault and node("BadJumps").is_visible()==fault
        assert node("Halt").is_visible()==bool(fault and t==last)
        assert node(mode.capitalize()).get_attribute("aria-pressed")=="true"
        r=traces[mode][t]
        normal=traces["normal"][t]
        assert node("Raw").text_content()==r["excerpt"]+("\n\n"+normal["excerpt"] if fault else "")
        assert node("Now").text_content()==f"第 {t} / {last} 拍 · {r['ns']} ns"
        assert ("窗口开放" in node("Input").text_content())==(r["slot"]=="1")
        if r["op"]=="host":
            assert r["arg"].upper() in node("Input").text_content()
        expected="valid=0，本拍没有新的读回。" if r["valid"]=="0" else f"参考数据 {r['want'].upper()} · corr={r['wc']} · unc={r['wu']}"
        assert node("Expected").text_content()==expected
        actual=values(r)
        ref=values(normal)
        visible=[z for pair in zip(ref,actual) for z in pair] if fault else actual
        assert node("Table").locator("b").all_text_contents()==visible
        assert node("Table").locator("b.sbDiff").all_text_contents()==[b for a,b in zip(ref,actual) if a!=b]
        assert ("sbDiff" in (node("Explain").get_attribute("class") or ""))==bool(fault and t>=first)

    check("normal",0)
    for key,t in [("Accum",6),("Repair",14),("Retry",19),("Capture",39)]:
        node(key).click()
        check("normal",t)
    for mode,(first,illegal,last) in MODES.items():
        node(mode.capitalize()).click()
        if mode!="normal":
            check(mode,first)
            node("Illegal").click()
            check(mode,illegal)
            node("Witness").click()
            check(mode,last)
            node("Prev").click()
            check(mode,illegal)
            node("Next").click()
            check(mode,last)
            node("First").click()
            check(mode,first)
        for t in range(last+1):
            node("Range").evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(mode,t)
        node("Normal").click()
        check("normal",last)
    print("PASS scrub all 118 samples, first divergence, illegal writes, diagnostic reads and terminal bounds",flush=True)

    node("Files").locator(":scope>summary").click()
    for key in ["controller","tb","readme"]:
        node("File").select_option(key)
        want="\n".join(f"{i+1}   "+s for i,s in enumerate(logs[key].rstrip().splitlines()))
        assert node("Source").text_content()==want
    node("Files").locator(":scope>summary").click()
    print("PASS scrub hashes, original readme, controller and testbench line numbers",flush=True)

    for width,dark in [(1440,False),(768,True),(390,False),(320,True)]:
        page.set_viewport_size({"width":width,"height":960})
        page.evaluate("dark=>document.documentElement.classList.toggle('dark',dark)",dark)
        for mode,(first,_,last) in MODES.items():
            node(mode.capitalize()).click()
            if mode!="normal":
                check(mode,first)
            fit(page)
            node("Range").focus()
            page.keyboard.press("End")
            check(mode,last)
            fit(page)
        node("Stale").click()
        node("Illegal").click()
        check("stale",28)
        if shots:
            node("Lab").screenshot(path=str(shots/f"scrub-{width}.png"))
        for key in ("Evidence","Files"):
            node(key).locator(":scope>summary").click()
        expect(node("Raw")).to_be_visible()
        expect(node("Source")).to_be_visible()
        fit(page)
        for key in ("Evidence","Files"):
            node(key).locator(":scope>summary").click()
        node("Normal").click()
        check("normal",28)
    print("PASS scrub 1440, 768, 390, 320 px, both themes, source and pin evidence",flush=True)

    page.set_viewport_size({"width":320,"height":960})
    page.goto(base+"/#/lesson/secded-flags")
    page.locator("#secdedLab[data-state=ready]").wait_for(timeout=15000)
    assert box.count()==0
    page.go_back()
    page.locator("#scrubLab[data-state=ready]").wait_for(timeout=15000)
    check("normal",0)
    node("Blind").click()
    check("blind",7)
    page.go_forward()
    page.locator("#secdedLab[data-state=ready]").wait_for(timeout=15000)
    assert box.count()==0
    page.go_back()
    page.locator("#scrubLab[data-state=ready]").wait_for(timeout=15000)
    check("normal",0)
    fit(page)
    print("PASS scrub mobile browser history between the original SRAM and the external controller",flush=True)

    page.set_viewport_size({"width":1280,"height":940})
    cases=[(k,"") for k in FILES]+[("normal",logs["blind"]),("stale",logs["steal"]),
            ("steal",logs["steal"].replace("ILLEGAL tick=34","ILLEGAL tick=35")),
            ("blind",logs["blind"].replace("unc=0 want=a5a51237 wu=1","unc=1 want=a5a51237 wu=1")),
            ("normal",logs["normal"].replace("tick=19 ","tick=18 ")),
            ("controller",logs["controller"].replace("BUG == 1","BUG == 0")),
            ("tb",logs["tb"].replace("tick!=42","tick!=41")),("readme",logs["readme"][:-30])]
    for key,body in cases:
        assert body!=logs[key]
        hits=[]
        def damage(route):
            hits.append(route.request.url)
            route.fulfill(json={"text":body})
        page.route(urls[key],damage)
        try:
            load(page,base,ROUTE,True)
            assert hits
            expect(box.locator("[role=alert]")).to_be_visible()
            assert box.locator("button,input,select").count()==0
        finally:
            page.unroute(urls[key],damage)
    load(page,base,ROUTE)
    check("normal",0)
    print(f"PASS scrub blocked all {len(cases)} missing, swapped and altered responses, then restored",flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int)
    parser.add_argument("--shots",type=Path)
    args=parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
    with service(args.port) as base, sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.set_default_timeout(6000)
        try:
            test(page,base,args.shots)
            assert not errors,errors
        finally:
            browser.close()


if __name__=="__main__":
    main()
