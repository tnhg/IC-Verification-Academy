"""Browser regression for the CDC replay. Uses a disposable read-only server."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

sys.dont_write_bytecode=True
ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").exists())
LAB=ROOT/"labs/cdcbus"
ROUTES=("project/cdcbus","lesson/cdc-sample","lesson/cdc-return")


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
    with tempfile.TemporaryDirectory(prefix="ic-cdcbus-ui-") as cache:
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


def data(base):
    library=get(base+"/api/library")
    item,=[p for p in library["projects"] if p["id"]=="cdcbus"]
    assert item["passed"]==12
    fault,=[f for f in item["files"] if f["path"]=="logs/cdcbus.fault.log"]
    urls=[base+"/api/text/"+k for k in [item["logKey"],fault["key"]]]
    logs=[(LAB/"logs"/name).read_text("utf8") for name in ("cdcbus.log","cdcbus.fault.log")]
    assert [get(u)["text"] for u in urls]==logs
    rows=[]
    for i,body in enumerate(logs):
        lines=body.splitlines()
        events=[]
        times=[n for n in range(15,85 if i else 190) if n%6==3 or n%10==4]
        for k,row in enumerate(lines):
            if not row.startswith("TRACE "):
                continue
            n=len(events)
            stamp=times[n]
            edge="S" if stamp%6==3 else "D"
            prefix=f"tick={n} ns={stamp} edge={edge} "
            assert row.startswith("TRACE "+prefix) and lines[k+1].startswith("AFTER "+prefix)
            events.append((f"{k+1}   "+row,f"{k+2}   "+lines[k+1]))
        assert len(times)==len(events)==(19 if i else 47)
        rows.append(events)
    for n in range(11):
        assert [x.split("   ",1)[1] for x in rows[0][n]]==[x.split("   ",1)[1] for x in rows[1][n]]
    assert "busy=1 req=0" in rows[0][11][1] and "busy=0 req=0" in rows[1][11][1]
    assert "ns=64 edge=D send=1 din=b2 busy=1 req=1 q1=1" in rows[1][13][1]
    assert "ns=84 edge=D" in rows[1][18][1] and "recv=0 dout=a1" in rows[1][18][1]
    return urls,logs,rows


def load(page,base,path,fail=False):
    url=base+"/#/"+path
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    state="error" if fail else "ready"
    page.locator(f'#main[data-route="{path}"] #cdcbusLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#cdcbusLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#cdcbusLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 && !e.closest('pre')
       && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def test(page,base,shots):
    urls,logs,frames=data(base)
    node=lambda name:page.locator("#cdcbus"+name)
    def check(t,bug):
        box=node("Lab")
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        maximum=18 if bug else 46
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==maximum)
        assert node("Range").get_attribute("max")==str(maximum)
        assert node("Range").input_value()==str(t)
        assert node("Raw").text_content().splitlines()[:2]==list(frames[int(bug)][t])
        assert node("Halt").is_visible()==bool(bug and t==18)
        assert node("Scope").locator("svg").count()==1

    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        for button,t,bug in [("Receive",7,0),("Diff",11,1),("Miss",13,1),("Fail",18,1),("Normal",18,0)]:
            node(button).click()
            check(t,bug)
            if button=="Miss":
                assert "54 和 64 ns" in node("Frame").inner_text()
                assert node("Scope").locator(".gap").count()==1
            if button=="Fail":
                assert "DELIVERY tick=18" in node("Raw").text_content()
        node("Prev").click()
        check(17,False)
        node("Next").click()
        check(18,False)
    print("PASS cdcbus three routes, breakpoint buttons, failure stop",flush=True)

    load(page,base,ROUTES[0])
    for mode,events in enumerate(frames):
        node("Fault" if mode else "Normal").click()
        for t in range(len(events)):
            node("Range").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(t,mode)
    print("PASS cdcbus 47+19 events match both source logs",flush=True)

    for width,dark in [(1440,False),(768,True),(390,False),(320,True)]:
        page.set_viewport_size({"width":width,"height":940})
        page.evaluate("dark=>document.documentElement.classList.toggle('dark',dark)",dark)
        node("Miss").click()
        check(13,True)
        node("Scope").scroll_into_view_if_needed()
        fit(page)
        if shots:
            node("Lab").screenshot(path=str(shots/f"cdcbus-{width}.png"))
        node("Fail").click()
        node("Lab").locator("summary").click()
        expect(node("Raw")).to_be_visible()
        fit(page)
        node("Lab").locator("summary").click()
        node("Normal").click()
        node("Range").focus()
        page.keyboard.press("End")
        check(46,False)
        assert "84 ns 已停止" in node("Scope").text_content()
        fit(page)
        node("Fault").click()
        check(18,True)
    print("PASS cdcbus 1440, 768, 390, 320 px, both themes, keyboard",flush=True)

    page.set_viewport_size({"width":1280,"height":950})
    for idx,body in [(0,""),(1,logs[1][:-130]),(0,logs[1]),(1,logs[0]),
                     (0,logs[0].replace("q1=1 q2=0","q1=0 q2=0",1)),
                     (1,logs[1].replace("busy=0 req=0 q1=1","busy=1 req=0 q1=1",1)),
                     (1,logs[1].replace("ns=84 word=b2","ns=84 word=a1")),
                     (1,logs[1].replace("EXIT 1\nDETECTED","EXIT 0\nDETECTED"))]:
        assert body!=logs[idx]
        page.route(urls[idx],lambda r:r.fulfill(json={"text":body}),times=1)
        load(page,base,ROUTES[0],True)
        expect(node("Lab").locator("[role=alert]")).to_be_visible()
        assert node("Lab").locator("button,input,svg").count()==0
    load(page,base,ROUTES[0])
    check(0,False)
    print("PASS cdcbus eight missing, swapped or altered logs blocked, then restored",flush=True)


    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("Miss").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="64 ns 回看本次漏采 "+lesson
        page.locator("#note").fill(draft)
        page.goto(base+"/#/home")
        link=page.locator(".rdResume")
        expect(link).to_have_attribute("href",f"#/{lesson}/at/work")
        link.click()
        check(13,True)
        expect(node("Lab")).to_be_in_viewport()
        page.goto(base+"/#/"+lesson+"/note")
        expect(page.locator("#note")).to_be_focused()
        expect(page.locator("#note")).to_have_value(draft)
        expect(page.locator("#rdNoteMark")).to_contain_text("13")
        page.locator("#rdNoteMark").click()
        check(13,True)
        expect(node("Lab")).to_be_in_viewport()
    print("PASS cdcbus lesson bookmarks and note restoration at fault tick=13",flush=True)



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
