"""Browser regression for the FIR reset button timing and paired log evidence. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/fir4"
ROUTE="lesson/fir4-button"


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
    with tempfile.TemporaryDirectory(prefix="ic-fir-button-ui-") as cache:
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
    page.locator(f'#main[data-route="{path}"] #firButtonLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#firButtonLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#firButtonLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 && !e.closest('pre')
       && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def digest(data):
    return sha256(data).hexdigest()


def records(base):
    # The authoritative evidence lives outside the public project menu.
    actual=ROOT/"research/round30/fir-board/reports"
    results=json.loads((actual/"results.json").read_bytes())
    item,=[q for q in get(base+"/api/library")["projects"] if q["id"]=="fir4"]
    keys={f["path"]:f["key"] for f in item["files"]}
    urls=[]
    texts=[]
    for side in ["original","revision"]:
        path="board/"+side+".log"
        urls.append(base+"/api/text/"+keys[path])
        content=(actual/side/"simulation.log").read_bytes()
        assert results[side]["commit"]==item["commit"]
        assert digest(content)==results[side]["files"]["simulation.log"]
        assert (LAB/path).read_bytes()==content
        assert get(urls[-1])["text"]==content.decode("utf8")
        texts.append(content.decode("utf8"))
    assert urls[0]!=urls[1]
    return urls,texts


def test(page,base,shots):
    urls,logs=records(base)
    node=lambda name:page.locator("#firButton"+name)
    box=node("Lab")
    load(page,base,ROUTE)
    assert box.get_attribute("data-run")=="2"
    assert node("Raw").get_attribute("open") is None
    node("Raw").locator("summary").click()
    states=["FETCH","SEND","WAIT_OUT","DRAIN"]
    for run,retired,offset in [(2,37,3),(3,1023,7),(4,3071,9),(5,4096,1),("short",4096,2)]:
        pulse=run=="short"
        name="Short" if pulse else "Run"+str(run)
        node(name).click()
        expect(box).to_have_attribute("data-run",str(run))
        expect(node(name)).to_have_attribute("aria-pressed","true")
        assert node("Raw").get_attribute("open") is not None
        begin,end=(54,56) if pulse else (38+2*run,39+2*run)
        for i,(side,raw) in enumerate(zip(["original","revision"],logs)):
            lines=raw.splitlines()
            excerpt="\n".join(f"{k}  {lines[k-1]}"for k in range(begin,end+1))
            assert node("Source"+str(i)).inner_text()==excerpt
            assert node("Path"+str(i)).inner_text()==f"board/{side}.log · 第 {begin}–{end} 行"
            if pulse:
                assert f"SHORT_PULSE duration_ns=3 captured={1-i} done={i}" in excerpt
                assert node("Wait"+str(i)).inner_text()==f"rst={1-i}，done={i}"
                assert node("Result"+str(i)).inner_text()==("没有捕获"if i else"捕获并重启")
            else:
                phase=run-2
                edge=(1,3)[i]
                assert f"retired={retired} phase_before_edge={phase}" in excerpt
                assert f"offset_ns={offset} previous={retired} first_clear_edge={edge}" in excerpt
                intro=node("Case").inner_text()
                assert states[phase] in intro and str(retired) in intro and f"再过 {offset} ns" in intro
                assert node("Result"+str(i)).inner_text()==f"第 {edge} 沿清零"
                assert node("Wait"+str(i)).inner_text()==f"换算等待 {10*edge-offset} ns"
        times=[2,5,10]if pulse else[offset,10,20,30]
        # Shift actual levels through a two-register model. The BIST samples the old second bit.
        original=[0,0]
        revised=[1,1]
        for j,t in enumerate(times):
            if j:
                node("Next").click()
            expect(box).to_have_attribute("data-step",str(j))
            assert box.get_attribute("data-ns")==str(t)
            assert node("Prev").is_disabled()==(j==0)
            assert node("Next").is_disabled()==(j==len(times)-1)
            assert node("Step"+str(j)).get_attribute("aria-pressed")=="true"
            assert f"相对 {t} ns"==node("Moment").inner_text()
            wave=node("Wave").locator("svg")
            assert f"相对时刻 {t} 纳秒" in wave.get_attribute("aria-label")
            mark=wave.locator("[stroke-dasharray]").get_attribute("d")
            xx=float(mark[1:].split()[0])
            assert abs(xx-(10+280*t/times[-1]))<1e-6
            edge=t%10==0
            for i,regs in enumerate((original,revised)):
                old=1-regs[-1]
                if edge:
                    button=int(not pulse)
                    regs[:]=[1-button,regs[0]]
                assert node("Bits"+str(i)).inner_text()==f"{regs[1]}{regs[0]} → rst={1-regs[1]}"
                expected=f"沿上读到 rst={old}"if edge else"此刻没有上升沿"
                assert node("Sample"+str(i)).inner_text()==expected
            assert len(node("Explain").inner_text())>=20
        node("Prev").press("Enter")
        expect(box).to_have_attribute("data-step",str(len(times)-2))
        node("Step0").click()
        expect(node("Prev")).to_be_disabled()
    print("PASS fir button | paired archives and numbered excerpts | 4 interruption phases + pulse | 19 timing marks and 38 register states",flush=True)
    for width in (1280,768,390,320):
        page.set_viewport_size({"width":width,"height":960})
        if width==390:
            page.get_by_role("button",name="深色模式").click()
        for name,step in [("Run2",0),("Run3",1),("Run4",2),("Run5",3),("Short",2)]:
            node(name).click()
            node("Step"+str(step)).click()
            fit(page)
            assert node("Bits1").evaluate("e=>e.clientHeight<2*parseFloat(getComputedStyle(e).fontSize)")
            assert node("Wave").locator("div span").evaluate_all(
                "a=>a.length>1 && a.every(e=>e.clientHeight<=1.9*parseFloat(getComputedStyle(e).fontSize))")
            if shots and name in ("Run4","Short"):
                box.screenshot(path=shots/f"fir-button-{name}-{width}.png")
    print("PASS fir button | 1280/768/390/320 | dark mode, keyboard and expanded raw logs",flush=True)
    for i,raw in enumerate(logs):
        for body in ("",logs[1-i],raw[:-22],raw.replace("offset_ns=9","offset_ns=1",1),
                     raw.replace("duration_ns=3","duration_ns=4",1)):
            assert body!=raw
            hits=[]
            def bad(route):
                hits.append(route.request.url)
                route.fulfill(json={"text":body})
            page.route(urls[i],bad)
            try:
                load(page,base,ROUTE,True)
                assert hits
                expect(box.get_by_role("alert")).to_be_visible()
                assert box.locator("button,pre,svg,input").count()==0
            finally:
                page.unroute(urls[i],bad)
        load(page,base,ROUTE)
    page.goto(base+"/#/project/fir4")
    jump=page.locator("#firIntro a[href='#/lesson/fir4-button']")
    jump.click()
    expect(box).to_have_attribute("data-state","ready")
    assert node("Raw").get_attribute("open") is None
    assert box.get_attribute("data-run")=="2"
    print("PASS fir button | 10 empty, swapped, truncated or edited records rejected | project link, clean recovery",flush=True)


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
        page.set_default_timeout(12000)
        try:
            test(page,base,args.shots)
            assert not errors,errors
        finally:
            browser.close()


if __name__=="__main__":
    main()
