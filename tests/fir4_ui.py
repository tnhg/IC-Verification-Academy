"""Browser regression for the FIR sample history, output matching, fault and calculator. Uses a disposable read-only server."""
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
ROUTES=("project/fir4","lesson/fir4-window","lesson/fir4-stall")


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
    with tempfile.TemporaryDirectory(prefix="ic-fir4-ui-") as cache:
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
    page.locator(f'#main[data-route="{path}"] #fir4Lab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#fir4Lab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#fir4Lab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 && !e.closest('pre')
       && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def digest(data):
    return sha256(data).hexdigest()


def unpack(path):
    stamps=json.loads((LAB/"evidence.json").read_text("utf8"))
    raw=(LAB/path).read_bytes()
    assert digest(raw)==stamps[path],path
    return raw


def data(base):
    item,=[p for p in get(base+"/api/library")["projects"] if p["id"]=="fir4"]
    assert item["passed"]==3
    source={s["path"]:s["key"] for s in item["files"]}
    urls=[base+"/api/text/"+k for k in (item["logKey"],source["logs/fir4.fault.log"])]
    logs=[unpack("logs/"+n).decode() for n in ["fir4.log","fir4.fault.log"]]
    assert [get(u)["text"] for u in urls]==logs
    for path,key in source.items():
        assert get(base+"/api/text/"+key)["text"]==(LAB/path).read_text("utf8"),path
    traces=[]
    for bug,log in enumerate(logs):
        lines=log.splitlines()
        rows=[]
        fields=lambda row:{k:int(v) for k,v in (s.split("=") for s in row.split()[1:])}
        h=[0,0,0]
        for i,line in enumerate(lines):
            if not line.startswith("TRACE "):
                continue
            t=len(rows)
            end=i+2 if lines[i+1].startswith("MISMATCH ") else i+1
            r=fields(line)
            z=fields(lines[end])
            assert r["tick"]==z["tick"]==t
            if r["rst"]:
                h=[0,0,0]
            elif r["iv"] and r["ir"]:
                h=[r["x"],*h[:2]]
            r.update(z)
            r["h"]=h
            r["excerpt"]="\n".join(f"{k+1}  {lines[k]}"for k in range(i,end+1))
            rows.append(r)
        assert len(rows)==15
        assert [t for t,r in enumerate(rows)if r["ov"] and r["exp_y"]!=r["y"]]==([7,8,9]if bug else [])
        assert [t for t,r in enumerate(rows)if r["h"]!=[r["z1"],r["z2"],r["z3"]]]==([3,4,5,6,7,8,9]if bug else [])
        traces.append(rows)
    return urls,logs,traces


def test(page,base,shots):
    urls,logs,traces=data(base)
    node=lambda name:page.locator("#fir4"+name)
    box=node("Lab")

    def check(t,bug):
        mode="fault" if bug else "normal"
        expect(box).to_have_attribute("data-mode",mode)
        expect(box).to_have_attribute("data-tick",str(t))
        expect(node("Range")).to_have_value(str(t))
        row=traces[bug][t]
        assert node("Source").text_content()==row["excerpt"],(mode,t)
        assert node("History").text_content()==" · ".join(str(row["z"+str(k)])for k in range(1,4))
        assert node("Expected").text_content()==" · ".join(map(str,row["h"]))
        assert node("InPins").text_content()==f'输入 · iv={row["iv"]} ir={row["ir"]}'
        assert node("OutPins").text_content()==f'输出 · ov={row["ov"]} ordy={row["ordy"]}'
        if row["ov"]:
            assert ("交付"if row["pop"]else "保持") in node("Out").inner_text()
            assert f'· {row["y"]}'in node("Out").inner_text()
        else:
            assert node("Out").inner_text()=="输出无效"
        assert node("Out").get_attribute("data-wrong")==str(bool(bug and t in (7,8,9))).lower()
        assert node("History").get_attribute("data-wrong")==str(bool(bug and 3<=t<=9)).lower()

    for path,initial in zip(ROUTES,(5,5,3)):
        load(page,base,path)
        check(initial,0)
        node("First").click()
        check(3,1)
        expect(box).to_have_attribute("data-item","3")
        node("Visible").click()
        check(7,1)
        node("Retire").click()
        check(8,1)
        node("Normal").click()
        check(8,0)
        node("Next").click()
        check(9,0)
        node("Prev").click()
        check(8,0)
    print("PASS fir4 three route initial states and 3/7/8 fault stops",flush=True)

    for bug in (0,1):
        node("Fault"if bug else"Normal").click()
        for t in range(15):
            node("Range").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(t,bug)
            assert node("Prev").is_disabled()==(t==0)
            assert node("Next").is_disabled()==(t==14)
        for n,(enter,seen,end,win)in enumerate([(1,3,5,[8,0,0,0]),(2,6,6,[-4,8,0,0]),(5,7,8,[16,-4,8,0]),
                                                (6,9,9,[0,16,-4,8]),(11,13,13,[-1,0,0,0])],1):
            node("Txn"+str(n)).click()
            check(enter,bug)
            pieces=[x*w for x,w in zip(win,[1,3,3,1])]
            for key,t in [("Visible",seen),("Retire",end),("Accept",enter)]:
                node(key).click()
                check(t,bug)
                expect(box).to_have_attribute("data-item",str(n))
                assert list(map(int,node("Window").locator("b").all_inner_texts()))==win
                earlier=0 if n==5 else n-1
                assert node("Window").locator("small").all_text_contents()==["新输入"]+[
                    f"第 {n-j} 笔" if j<=earlier else "复位补 0" for j in range(1,4)]
                assert node("SeenRow").evaluate("e=>e.hidden")== (t==seen)
                assert node("SeenLine").text_content()==("" if t==seen else traces[bug][seen]["excerpt"])
                assert node("EntryLine").text_content()==("" if t==enter else traces[bug][enter]["excerpt"])
                assert f"游标第 {t} 拍" in node("EvidenceTitle").text_content()
                assert list(map(int,node("Window").locator("strong").all_inner_texts()))==pieces
                assert f"合计 {sum(pieces)}，" in node("Sum").inner_text()
                y=traces[bug][seen]["y"]
                assert f"y={y}。" in node("Actual").inner_text()
    print("PASS fir4 30 measured trace pairs and 10 transaction paths incl. simultaneous push/pop",flush=True)

    node("WhatIf").locator("summary").click()
    initial=node("Source").text_content()
    for value in ("-32768","-1","0","1","32767","1.5","32768","-32769",""):
        node("Try").fill(value)
        if value.lstrip("-").isdigit() and -32768<=int(value)<=32767:
            expect(node("Calc")).to_contain_text(f"取整得 {int(value)//8}。")
        else:
            expect(node("Calc")).to_contain_text("请输入")
        assert node("Source").text_content()==initial
    node("Zero").click()
    expect(node("Try")).to_have_value("0")
    node("Minus").click()
    expect(node("Try")).to_have_value("-1")
    node("Txn3").click()
    node("Zero").click()
    expect(node("Calc")).to_contain_text("12 ÷ 8 = 1.5")
    node("Reset").click()
    expect(node("Try")).to_have_value("16")
    expect(node("Calc")).to_contain_text("28 ÷ 8 = 3.5")
    print("PASS fir4 what-if arithmetic, range checks and raw trace isolation",flush=True)

    for width in (1280,768,390,320):
        page.set_viewport_size({"width":width,"height":970})
        load(page,base,ROUTES[0])
        node("First").click()
        check(3,1)
        fit(page)
        node("Visible").click()
        check(7,1)
        fit(page)
        assert node("Txn3").locator("b").evaluate("e=>e.clientHeight<=1.5*parseFloat(getComputedStyle(e).fontSize)")
        assert node("Txn5").locator("b").evaluate("e=>e.clientHeight<=1.5*parseFloat(getComputedStyle(e).fontSize)")
        if shots:
            box.screenshot(path=shots/f"fir4-{width}.png")
        node("WhatIf").locator("summary").click()
        node("Raw").locator("summary").click()
        node("Try").fill("-32768")
        fit(page)
        for key in ("Retire","Txn5","Normal","Visible"):
            node(key).click()
            fit(page)
    print("PASS fir4 widths 1280/768/390/320, calculator and raw evidence",flush=True)

    cases=[(0,""),(1,""),(0,logs[1]),(1,logs[0]),(0,logs[0][:-50]),
           (1,logs[1].replace("tick=3 z1=16","tick=3 z1=-4",1)),
           (1,logs[1].replace("tick=7 pop=0","tick=7 pop=1",1))]
    for idx,body in cases:
        hits=[]
        def damaged(route):
            hits.append(route.request.url)
            route.fulfill(json={"text":body})
        page.route(urls[idx],damaged)
        try:
            load(page,base,ROUTES[0],True)
            assert hits
        finally:
            page.unroute(urls[idx],damaged)
        expect(box.locator("[role=alert]")).to_be_visible()
        assert box.locator("button,input,select").count()==0
    load(page,base,ROUTES[0])
    check(5,0)
    print("PASS fir4 seven missing, swapped, truncated or edited evidence cases refused and recovery",flush=True)

    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("First").click()
        node("Visible").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="第七拍看见错值 "+lesson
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
    print("PASS fir4 lesson bookmarks and note restoration at fault tick=7",flush=True)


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
