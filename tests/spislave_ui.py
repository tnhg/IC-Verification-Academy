"""Browser regression for the SPI frame, sample, commit and fault replay. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/spislave"
ROUTES=("project/spislave","lesson/spi-edge","lesson/spi-commit")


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
    with tempfile.TemporaryDirectory(prefix="ic-spislave-ui-") as cache:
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
    page.locator(f'#main[data-route="{path}"] #spislaveLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#spislaveLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#spislaveLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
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
    item,=[p for p in get(base+"/api/library")["projects"] if p["id"]=="spislave"]
    assert item["passed"]==1
    source={s["path"]:s["key"] for s in item["files"]}
    urls=[base+"/api/text/"+k for k in (item["logKey"],source["logs/spislave.fault.log"])]
    logs=[unpack("logs/"+n).decode() for n in ["spislave.log","spislave.fault.log"]]
    assert [get(u)["text"] for u in urls]==logs
    for path in ["timeline.sv","model.py","sweep.sv","vendor/spislave/rtl/spi_slave.v",
                 "vendor/spislave/tb/tb_baby_spi_top.v","logs/wave.log"]:
        assert get(base+"/api/text/"+source[path])["text"]==(LAB/path).read_text("utf8")
    traces=[]
    for bug,raw in enumerate(logs):
        rows={}
        for line_num,line in enumerate(raw.splitlines(),1):
            if not line.startswith("TRACE "):
                continue
            r=dict(x.split("=")for x in line.split()[1:])
            t=int(r["tick"])
            if t<0:
                continue
            assert t not in rows
            r["excerpt"]=("spislave.fault.log" if bug else "spislave.log")+f"\n{line_num}   "+line
            rows[t]=r
        assert list(rows)==list(range(845))
        assert [t for t,r in rows.items() if r["ew"]!=r["we"]]==([270,550,558] if bug else [])
        for k,ek,n in [("q","eq",271),("miso","em",362)]:
            assert [t for t,r in rows.items() if r[k]!=r[ek]][:1]==([n] if bug else [])
        traces.append(rows)
    return urls,logs,traces


def test(page,base,shots):
    urls,logs,traces=data(base)
    node=lambda key:page.locator("#spislave"+key)
    box=node("Lab")

    def pins(r):
        return [r[k].upper() for k in ("cs_n","sclk","mosi","miso","we","q")]

    def check(t,bug):
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        assert node("Range").input_value()==str(t)
        assert node("Range").get_attribute("max")=="844"
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==844)
        row=traces[int(bug)][t]
        assert node("Source").text_content()==row["excerpt"]
        assert node("Pins").locator("b").all_text_contents()==pins(row)
        assert node("Time").text_content()==f"第 {t} 拍 · {t*10+6} ns"

    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        for name,t,bug in [("Frame1",76,0),("Bit0",12,0),("Bit15",132,0),("HighZ",140,0),
                           ("Cut",268,0),("Next",269,0),("First",270,1),("Prev",269,1),
                           ("Next",270,1),("Store",271,1),("Read",364,1),("Normal",364,0),
                           ("Pulse",558,0),("Next",559,0),("Tail",772,0),("First",270,1)]:
            node(name).click()
            check(t,bug)
        assert "首次偏离" in node("Explain").inner_text()
        assert node("Pins").locator("[data-match=false]").count()==1
        assert node("Bit15").is_disabled() and node("Bit15").inner_text()=="×"
        node("Range").press("End")
        check(844,1)
        node("Range").press("Home")
        check(0,1)
        node("Range").press("ArrowRight")
        check(1,1)
    print("PASS spislave three routes, early write, stored data, first bad read, trailer, keyboard",flush=True)

    for bug,rows in enumerate(traces):
        node("Fault" if bug else "Normal").click()
        node("Start").click()
        result=box.evaluate("""box=>{
          const get=k=>box.querySelector('#spislave'+k), rows=[]
          while(rows.length<850){
            rows.push([Number(box.dataset.tick),get('Source').textContent,
                     Array.from(get('Pins').querySelectorAll('b'),b=>b.textContent),
                     get('Pins').querySelectorAll('[data-match=false]').length])
            if(get('Next').disabled)break
            get('Next').click()
          }
          return rows
        }""")
        assert len(result)==len(rows)
        for (t,raw,actual,misses),(n,r) in zip(result,rows.items()):
            assert t==n and r["excerpt"]==raw
            assert actual==pins(r)
            assert misses==sum(r[k]!=r[ek] for k,ek in [("q","eq"),("we","ew"),("miso","em")])
        starts=[t for t,r in rows.items() if t>0 and r["cs_n"]=="0" and rows[t-1]["cs_n"]=="1"]
        assert starts==[8,152,288,432,640]
        for idx,start in enumerate(starts):
            node("Frame"+str(idx+1)).click()
            end=next(t for t,r in rows.items() if t>start and r["cs_n"]=="1")
            edge=[t for t in range(start,end) if rows[t]["sclk"]=="1" and rows[t-1]["sclk"]=="0"]
            assert len(edge)==[16,15,16,24,24][idx]
            wire="miso" if rows[edge[0]]["mosi"]=="1" else "mosi"
            actual=box.evaluate("""box=>{
              const get=k=>box.querySelector('#spislave'+k), out=[]
              for(let j=0;j<16;j++){
                const btn=get('Bit'+j)
                if(btn.disabled)continue
                btn.click()
                out.push([+box.dataset.tick,btn.textContent,btn.getAttribute('aria-pressed')])
              }
              return out
            }""")
            want=[[t,rows[t]["mosi" if j<8 else wire],"true"]for j,t in enumerate(edge[:16])]
            assert actual==want,(actual,want)
            value="缺一位" if len(edge)<16 else f"{int(''.join(rows[t][wire]for t in edge[8:16]),2):02X}"
            assert node("Decoded").inner_text().endswith(value)
    print("PASS spislave 1690 measured samples, all 158 valid command/data selections and 10 frame decodes",flush=True)

    for width in (1280,768,390,320):
        page.set_viewport_size({"width":width,"height":970})
        load(page,base,ROUTES[0])
        node("First").click()
        check(270,1)
        fit(page)
        box.locator("summary").click()
        fit(page)
        if shots:
            box.screenshot(path=shots/f"spislave-{width}.png")
        for key in ("Read","Frame4","Tail","HighZ"):
            node(key).click()
            fit(page)
    print("PASS spislave widths 1280/768/390/320 and expanded raw evidence",flush=True)

    cases=[(0,""),(1,""),(0,logs[1]),(1,logs[0]),(0,logs[0][:-50]),
           (1,logs[1].replace("tick=270 ","tick=271 ",1))]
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
    check(0,False)
    print("PASS spislave missing, swapped, truncated or edited evidence is refused and recovers",flush=True)



    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("First").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="回看少一位的写 "+lesson
        page.locator("#note").fill(draft)
        page.goto(base+"/#/home")
        link=page.locator(".rdResume")
        expect(link).to_have_attribute("href",f"#/{lesson}/at/work")
        link.click()
        check(270,True)
        expect(node("Lab")).to_be_in_viewport()
        page.goto(base+"/#/"+lesson+"/note")
        expect(page.locator("#note")).to_be_focused()
        expect(page.locator("#note")).to_have_value(draft)
        expect(page.locator("#rdNoteMark")).to_contain_text("270")
        page.locator("#rdNoteMark").click()
        check(270,True)
        expect(node("Lab")).to_be_in_viewport()
    print("PASS spislave lesson bookmarks and note restoration at fault tick=270",flush=True)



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
