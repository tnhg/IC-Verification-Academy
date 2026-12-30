"""Browser regression for the RAM UVM replay. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/memuvm"
ROUTES=("project/memuvm","lesson/memuvm-path","lesson/memuvm-reset")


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
    with tempfile.TemporaryDirectory(prefix="ic-memuvm-ui-") as cache:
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
    item,=[p for p in library["projects"] if p["id"]=="memuvm"]
    assert item["passed"]==3
    source={s["path"]:s["key"] for s in item["files"]}
    keys=[item["logKey"],source["logs/memuvm.fault.log"],source["logs/seed-1.fault.log"]]
    urls=[base+"/api/text/"+k for k in keys]
    logs=[(LAB/"logs"/name).read_text("utf8") for name in ("memuvm.log","memuvm.fault.log","seed-1.fault.log")]
    assert [get(u)["text"] for u in urls]==logs
    for path in ["vendor/memuvm/rtl/sync_memory.sv","vendor/memuvm/tb/mem_pkg.sv","probe.sv","logs/seed-1.log"]:
        assert get(base+"/api/text/"+source[path])["text"]==(LAB/path).read_text("utf8")
    frames=[]
    for i,log in enumerate(logs[:2]):
        lines=log.splitlines()
        events=[]
        for n,line in enumerate(lines):
            if not line.startswith("TRACE "):
                continue
            row=dict(x.split("=") for x in line.split()[1:])
            t=len(events)
            assert int(row["tick"])==t and int(row["ps"])==5001+t*10000
            assert (row["cell0"]!=row["model0"])==bool(i and t>=7)
            assert (row["data"]!=row["exp_data"])==bool(i and t>=9)
            assert row["valid"]==row["exp_valid"]
            row["excerpt"]=f"{n+1}   "+line
            events.append(row)
        assert len(events)==(11 if i else 12)
        frames.append(events)
    report=[f"{n+1}   "+line for n,line in enumerate(logs[2].splitlines()) if line.startswith("UVM_ERROR /")]
    assert len(report)==2 and "2785001" in report[0] and "2795001" in report[1]
    return urls,logs,frames,report


def load(page,base,path,fail=False):
    url=base+"/#/"+path
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    state="error" if fail else "ready"
    page.locator(f'#main[data-route="{path}"] #memuvmLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#memuvmLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#memuvmLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 && !e.closest('pre')
       && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def test(page,base,shots):
    urls,logs,frames,report=data(base)
    node=lambda name:page.locator("#memuvm"+name)
    def check(t,bug,tap=True):
        box=node("Lab")
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        maximum=10 if bug else 11
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==maximum)
        assert node("Range").get_attribute("max")==str(maximum)
        assert node("Range").input_value()==str(t)
        row=frames[int(bug)][t]
        assert node("Raw").text_content().splitlines()[0]==row["excerpt"]
        assert node("Time").text_content()==row["ps"]+" ps"
        assert node("Halt").is_visible()==bool(bug and t==10)
        assert node("Pins").locator("b").all_text_contents()==[row[k].upper() for k in ["rst_n","req","we","addr","wdata"]]
        assert node("-valid").text_content()==row["valid"]
        assert node("-data").text_content()==row["data"].upper()
        if tap:
            assert node("-cell0").text_content()==row["cell0"].upper()
        else:
            assert node("-cell0").count()==0
        assert node("Lab").locator("tr.muWrong").count()==int(bool(tap and bug and t>=7))+int(bool(bug and t>=9))
        assert node("Errors").text_content().splitlines()==report
    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        expect(node("Lab").locator(":scope > p").first).to_contain_text("Icarus 独立短测")
        expect(node("Lab").locator(":scope > p").first).to_contain_text("UVM 种子 1 的报告单独计时")
        for name,t,mode in [("Read",3,0),("Diff",7,1),("Normal",7,0),("Fail",9,1),("Hold",10,1)]:
            node(name).click()
            check(t,mode)
            if name=="Diff":
                assert "首次内部偏差" in node("Explain").inner_text()
            if name=="Fail":
                assert "RDATA" in node("Explain").inner_text()
            if name=="Hold":
                assert "HOLD" in node("Explain").inner_text()
                assert "FATAL: probe.sv" in node("Raw").text_content()
        node("Prev").click()
        check(9,True)
        node("Next").click()
        check(10,True)
    print("PASS memuvm three routes, reset, RDATA, HOLD and halt",flush=True)
    load(page,base,ROUTES[0])
    node("Practice").locator(":scope > summary").click()
    for mode,events in enumerate(frames):
        node("Fault" if mode else "Normal").click()
        for t,row in enumerate(events):
            node("Range").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(t,mode)
            count=row["req"]==row["rst_n"]=="1"
            node("Skip" if count else "Add").click()
            assert "再看控制线" in node("Result").text_content()
            node("Add" if count else "Skip").click()
            assert "正确" in node("Result").text_content()
    node("Practice").locator(":scope > summary").click()
    print("PASS memuvm all 12+11 events, pin values, debug data and transaction counts",flush=True)
    node("Diff").click()
    node("Tap").uncheck()
    check(7,True,False)
    assert "无法确认" in node("Explain").text_content()
    node("Next").click()
    check(8,True,False)
    node("Next").click()
    check(9,True,False)
    node("Diff").click()
    check(7,True)
    for width,dark in [(1440,False),(768,True),(390,False),(320,True)]:
        page.set_viewport_size({"width":width,"height":960})
        page.evaluate("dark=>document.documentElement.classList.toggle('dark',dark)",dark)
        node("Fail").click()
        check(9,True)
        fit(page)
        if shots:
            node("Lab").screenshot(path=str(shots/f"memuvm-{width}.png"))
        node("Lab").locator(":scope > details").last.locator(":scope>summary").click()
        node("Report").locator(":scope>summary").click()
        expect(node("Raw")).to_be_visible()
        expect(node("Errors")).to_be_visible()
        fit(page)
        node("Report").locator(":scope>summary").click()
        node("Lab").locator(":scope > details").last.locator(":scope>summary").click()
        node("Normal").click()
        node("Range").focus()
        page.keyboard.press("End")
        check(11,False)
        assert "没有这一拍" in node("Explain").text_content()
        fit(page)
        node("Fault").click()
        check(10,True)
    print("PASS memuvm 1440, 768, 390, 320 px, both themes, keyboard and hidden tap",flush=True)

    page.set_viewport_size({"width":1280,"height":950})
    for idx,body in [(0,""),(1,logs[1][:-130]),(0,logs[1]),(1,logs[0]),
                     (0,logs[0].replace("cycles=12","cycles=11",1)),
                     (1,logs[1].replace("cell0=a7","cell0=58",1)),
                     (1,logs[1].replace("EXIT 1\nDETECTED","EXIT 0\nDETECTED")),
                     (2,logs[2].replace("2795001","2795002")),
                     (2,logs[2].replace("HOLD","SKIP"))]:
        assert body!=logs[idx]
        page.route(urls[idx],lambda r:r.fulfill(json={"text":body}),times=1)
        load(page,base,ROUTES[0],True)
        expect(node("Lab").locator("[role=alert]")).to_be_visible()
        assert node("Lab").locator("button,input,select").count()==0
    load(page,base,ROUTES[0])
    check(0,False)
    print("PASS memuvm nine missing, swapped or altered logs blocked, then restored",flush=True)

    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("Diff").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="回看误写 "+lesson
        page.locator("#note").fill(draft)
        page.goto(base+"/#/home")
        link=page.locator(".rdResume")
        expect(link).to_have_attribute("href",f"#/{lesson}/at/work")
        link.click()
        check(7,True)
        expect(node("Lab")).to_be_in_viewport()
        page.goto(base+"/#/"+lesson+"/note")
        expect(page.locator("#note")).to_be_focused()
        expect(page.locator("#note")).to_have_value(draft)
        expect(page.locator("#rdNoteMark")).to_contain_text("7")
        page.locator("#rdNoteMark").click()
        check(7,True)
        expect(node("Lab")).to_be_in_viewport()
    print("PASS memuvm lesson bookmarks and note restoration at fault tick=7",flush=True)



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
