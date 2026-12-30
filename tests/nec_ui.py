"""Browser regression for the NEC envelope, snapshot and fault replay. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/nec"
ROUTES=("project/nec","lesson/nec-envelope","lesson/nec-snapshot")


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
    with tempfile.TemporaryDirectory(prefix="ic-nec-ui-") as cache:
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
    page.locator(f'#main[data-route="{path}"] #necLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#necLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#necLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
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
    item,=[p for p in get(base+"/api/library")["projects"] if p["id"]=="nec"]
    assert item["passed"]==4
    source={s["path"]:s["key"] for s in item["files"]}
    urls=[base+"/api/text/"+k for k in (item["logKey"],source["logs/nec.fault.log"])]
    logs=[unpack("logs/"+n).decode() for n in ["nec.log","nec.fault.log"]]
    assert [get(u)["text"] for u in urls]==logs
    for path in ["timeline.sv","model.py","vendor/nec/src/project.v","vendor/nec/test/test.py","logs/ci.xml","logs/formats.log"]:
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
            r["excerpt"]=("nec.fault.log" if bug else "nec.log")+f"\n{line_num}   "+line
            rows[t]=r
        assert list(rows)==sorted(rows) and max(rows)==432037
        assert [t for t,r in rows.items() if r["env"]!=r["we"]][:1]==([56250] if bug else [])
        assert rows[216000]["busy"]=="0" and rows[216010]["busy"]=="1"
        assert rows[432030]["rst_n"]=="0" and rows[432030]["busy"]=="0"
        traces.append(rows)
    return urls,logs,traces


def test(page,base,shots):
    urls,logs,traces=data(base)
    node=lambda key:page.locator("#nec"+key)
    box=node("Lab")

    def check(t,bug):
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        assert node("Range").input_value()==str(t)
        assert node("Range").get_attribute("max")=="432037"
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==432037)
        row=traces[int(bug)][t]
        assert node("Source").text_content()==row["excerpt"]
        pins=[row[k]+(" · 应为 "+row[w] if row[k]!=row[w] else "")for k,w in zip(("busy","env","ir"),("wb","we","wi"))]
        assert node("Pins").locator("b").all_text_contents()==pins
        assert node("Time").text_content().startswith(f"第 {t:,} 拍 · ")

    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        for name,t,bug in [("Load",2002,0),("Busy",6002,0),("Last",216000,0),("Prev",215999,0),
                           ("Frame2",216010,0),("Reset",432030,0),("First",56250,1),("Prev",56249,1),
                           ("Next",56250,1),("Normal",56250,0),("Fault",56250,1)]:
            node(name).click()
            check(t,bug)
        assert "首次偏离" in node("Explain").inner_text()
        assert node("Compare").locator(".necPulse > div span").all_text_contents()==["静默 1 格 → 0","静默 3 格 → 1"]
        assert node("Pins").locator("[data-match=false]").count()==2
        node("Range").press("End")
        check(432037,1)
        node("Range").press("Home")
        check(0,1)
        node("Range").press("ArrowRight")
        check(2,1)
    print("PASS nec three routes, SEND acceptance, early mismatch, reset cancellation and keyboard navigation",flush=True)

    for bug,rows in enumerate(traces):
        node("Fault" if bug else "Normal").click()
        node("Start").click()
        result=box.evaluate("""box=>{
          const get=k=>box.querySelector('#nec'+k), rows=[]
          while(rows.length<200){
            rows.push([Number(box.dataset.tick),get('Source').textContent,
                     Array.from(get('Pins').querySelectorAll('b'),b=>b.textContent)])
            if(get('Next').disabled)break
            get('Next').click()
          }
          return rows
        }""")
        assert len(result)==len(rows)
        for (t,raw,pins),(n,r) in zip(result,rows.items()):
            assert t==n and r["excerpt"]==raw
            assert pins==[r[k]+(" · 应为 "+r[w] if r[k]!=r[w] else "")for k,w in zip(("busy","env","ir"),("wb","we","wi"))]
        for idx,start in enumerate((0,216010)):
            node("Frame"+str(idx+1)).click()
            edge=[]
            prev="0"
            for t,r in rows.items():
                if start<=t<start+216000 and r["env"]!=prev:
                    edge.append(t)
                    prev=r["env"]
            assert len(edge)==68
            bits=[(edge[4+2*i]-edge[3+2*i])//1125 for i in range(32)]
            assert set(bits)=={1,3}
            groups=[f"{sum((1<<bit)for bit in range(8) if bits[byte*8+bit]==3):02X}" for byte in range(4)]
            assert box.get_attribute("data-bytes")==" ".join(groups)
            assert node("Fields").locator("b").all_text_contents()==groups
            actual=box.evaluate("""box=>{
              const get=k=>box.querySelector('#nec'+k), out=[]
              for(let j=0;j<4;j++){
                get('Byte'+j).click()
                for(let i=0;i<8;i++){
                  get('Bit'+i).click()
                  out.push([+box.dataset.bit,get('Bit'+i).querySelector('b').textContent,get('Measure').textContent])
                }
              }
              return out
            }""")
            want=[[i,str(int(n==3)),f"第 {i} 位 · {edge[4+2*i]:,} − {edge[3+2*i]:,} = {n*1125:,} 拍"] for i,n in enumerate(bits)]
            assert actual==want,[(a,b)for a,b in zip(actual,want) if a!=b]
    print("PASS nec every archived nonnegative sample, 128 bit selections and all 4 measured decodes",flush=True)

    for width in (1280,768,390,320):
        page.set_viewport_size({"width":width,"height":970})
        load(page,base,ROUTES[0])
        node("First").click()
        check(56250,1)
        fit(page)
        box.locator("summary").click()
        fit(page)
        if shots:
            box.screenshot(path=shots/f"nec-{width}.png")
        node("Last").click()
        fit(page)
        node("Frame2").click()
        fit(page)
        node("Reset").click()
        fit(page)
    print("PASS nec widths 1280/768/390/320 and expanded raw evidence",flush=True)

    cases=[(0,""),(1,""),(0,logs[1]),(1,logs[0]),(0,logs[0][:-50]),
           (1,logs[1].replace("tick=56250 ","tick=56251 ",1))]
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
    print("PASS nec missing, swapped, truncated or edited evidence is refused and recovers",flush=True)



    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("First").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="回看地址反码 "+lesson
        page.locator("#note").fill(draft)
        page.goto(base+"/#/home")
        link=page.locator(".rdResume")
        expect(link).to_have_attribute("href",f"#/{lesson}/at/work")
        link.click()
        check(56250,True)
        expect(node("Lab")).to_be_in_viewport()
        page.goto(base+"/#/"+lesson+"/note")
        expect(page.locator("#note")).to_be_focused()
        expect(page.locator("#note")).to_have_value(draft)
        expect(page.locator("#rdNoteMark")).to_contain_text("56250")
        page.locator("#rdNoteMark").click()
        check(56250,True)
        expect(node("Lab")).to_be_in_viewport()
    print("PASS nec lesson bookmarks and note restoration at fault tick=56250",flush=True)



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
