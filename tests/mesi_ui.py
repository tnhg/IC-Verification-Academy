"""Browser regression for the MESI replay. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/mesi"
ROUTES=("project/mesi","lesson/mesi-state","lesson/mesi-proof")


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
    with tempfile.TemporaryDirectory(prefix="ic-mesi-ui-") as cache:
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
    item,=[p for p in library["projects"] if p["id"]=="mesi"]
    assert item["passed"]==4
    source={s['path']:s['key'] for s in item['files']}
    urls=[base+"/api/text/"+k for k in [item["logKey"],source["logs/mesi.fault.log"]]]
    logs=[(LAB/"logs"/name).read_text("utf8") for name in ("mesi.log","mesi.fault.log")]
    assert [get(u)["text"] for u in urls]==logs
    for path in ("logs/formal.log","logs/formal.fault.log","logs/counterexample.vcd","logs/ownership.vcd"):
        assert get(base+"/api/text/"+source[path])["text"]==(LAB/path).read_text("utf8")
    frames=[]
    for i,log in enumerate(logs):
        lines=log.splitlines()
        events=[]
        for n,line in enumerate(lines):
            if not line.startswith("TRACE "):
                continue
            assert line.startswith(f"TRACE tick={len(events)} ")
            assert lines[n+1].startswith(f"AFTER tick={len(events)} ")
            events.append((f"{n+1}   "+line,f"{n+2}   "+lines[n+1]))
        assert len(events)==(3 if i else 14)
        frames.append(events)
    assert frames[0][2][0].split("   ")[1]==frames[1][2][0].split("   ")[1]
    assert frames[0][2][1].endswith("state=ISS expected=ISS")
    assert frames[1][2][1].endswith("state=IMS expected=ISS")
    edges={}
    for i,line in enumerate(logs[0].splitlines(),1):
        if not line.startswith("EDGE "):
            continue
        row=dict(token.split("=") for token in line.split()[1:])
        key=(row["state"],row["rd"]+row["wr"])
        assert key not in edges
        edges[key]=(row["next"],f"{i}   "+line)
    states={k for k,_ in edges}
    assert len(states)==11 and len(edges)==141
    for s in states:
        invalid=sum((c=="I")<<i for i,c in enumerate(s))
        for rd in range(8):
            for wr in range(8):
                legal=not rd&wr and bin(wr|(rd&invalid)).count("1")<=1
                assert ((s,f"{rd:03b}{wr:03b}") in edges)==legal
    return urls,logs,frames,edges


def load(page,base,path,fail=False):
    url=base+"/#/"+path
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    state="error" if fail else "ready"
    page.locator(f'#main[data-route="{path}"] #mesiLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#mesiLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#mesiLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 && !e.closest('pre')
       && !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def test(page,base,shots):
    urls,logs,frames,edges=data(base)
    node=lambda name:page.locator("#mesi"+name)
    def check(t,bug):
        box=node("Lab")
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        maximum=2 if bug else 13
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==maximum)
        assert node("Range").get_attribute("max")==str(maximum)
        assert node("Range").input_value()==str(t)
        assert node("Raw").text_content().splitlines()[:2]==list(frames[int(bug)][t])
        assert node("Halt").is_visible()==bool(bug and t==2)
        assert node("Lab").locator(".msPeers>div").count()==3
        assert node("Lab").locator(".msWrong").count()==int(bool(bug and t==2))
    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        for button,t,mode in [("Diff",2,1),("Fail",2,1),("Normal",2,0),("Shared",5,0),("Upgrade",12,0)]:
            node(button).click()
            check(t,mode)
            if button=="Fail":
                assert node("ProofRows").is_visible()
                assert "NEXT_STATE tick=2" in node("Raw").text_content()
                assert "SMT step=3 rst_n=1 rd=100 wr=010 state=IMS" in node("ProofRaw").text_content()
                assert "P2" in node("ProofRows").inner_text() and "P8" in node("ProofRows").inner_text()
        node("Next").click()
        check(13,False)
        node("Prev").click()
        check(12,False)
    print("PASS mesi three routes, breakpoints, proof steps and simulation halt",flush=True)
    load(page,base,ROUTES[0])
    for mode,events in enumerate(frames):
        node("Fault" if mode else "Normal").click()
        for t in range(len(events)):
            node("Range").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(t,mode)
    print("PASS mesi all 14+3 events match independent simulation records",flush=True)
    node("Map").locator(":scope > summary").click()
    all_edges=page.evaluate("""()=>{
      const observed=[],state=document.querySelector('#mesiState'),input=document.querySelector('#mesiInput')
      for(const s of [...state.options].map(o=>o.value)){
        state.value=s;state.dispatchEvent(new Event('change'))
        for(const v of [...input.options].map(o=>o.value)){
          input.value=v;input.dispatchEvent(new Event('change'))
          observed.push([s,v,document.querySelector('#mesiEdge b').textContent,document.querySelector('#mesiRawEdge').textContent])
        }
      }
      return observed
    }""")
    assert len(all_edges)==len(edges)
    assert {(s,v) for s,v,_,_ in all_edges}==set(edges)
    for s,v,label,raw in all_edges:
        new,expected=edges[s,v]
        assert label==s+" → "+new and raw==expected
    node("Restart").click()
    for code,state in [("001000","EII"),("010000","SSI"),("100000","SSS"),("000100","IIM")]:
        node("Input").select_option(code)
        assert node("Step").is_enabled()
        node("Step").click()
        assert node("State").input_value()==state
    assert node("Trail").inner_text()=="III → EII → SSI → SSS → IIM"
    node("Undo").click()
    assert node("State").input_value()=="SSS"
    node("Input").select_option("111000")
    assert node("Step").is_disabled()
    assert "没有总线请求" in node("Edge").inner_text()
    print("PASS mesi 11 reachable states and 141 legal edges, path history and self-loop",flush=True)
    for width,dark in [(1440,False),(768,True),(390,False),(320,True)]:
        page.set_viewport_size({"width":width,"height":960})
        page.evaluate("dark=>document.documentElement.classList.toggle('dark',dark)",dark)
        node("Fail").click()
        check(2,True)
        fit(page)
        if shots:
            node("Lab").screenshot(path=str(shots/f"mesi-{width}.png"))
        node("Lab").locator(":scope > details").last.locator(":scope>summary").click()
        expect(node("Raw")).to_be_visible()
        fit(page)
        node("Lab").locator(":scope > details").last.locator(":scope>summary").click()
        node("Normal").click()
        node("Range").focus()
        page.keyboard.press("End")
        check(13,False)
        assert "无后续记录" in node("Compare").text_content()
        fit(page)
        node("Fault").click()
        check(2,True)
    print("PASS mesi 1440, 768, 390, 320 px, both themes and keyboard",flush=True)

    page.set_viewport_size({"width":1280,"height":950})
    for idx,body in [(0,""),(1,logs[1][:-130]),(0,logs[1]),(1,logs[0]),
                     (0,logs[0].replace("reached=19","reached=17",1)),
                     (0,logs[0].replace("EDGE state=III","EDGE state=IIS",1)),
                     (1,logs[1].replace("SMT step=3","SMT step=2")),
                     (1,logs[1].replace("EXIT 1\nDETECTED","EXIT 0\nDETECTED"))]:
        assert body!=logs[idx]
        page.route(urls[idx],lambda r:r.fulfill(json={"text":body}),times=1)
        load(page,base,ROUTES[0],True)
        expect(node("Lab").locator("[role=alert]")).to_be_visible()
        assert node("Lab").locator("button,input,select").count()==0
    load(page,base,ROUTES[0])
    check(0,False)
    print("PASS mesi eight missing, swapped or altered logs blocked, then restored",flush=True)

    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("Diff").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="回看 IMS "+lesson
        page.locator("#note").fill(draft)
        page.goto(base+"/#/home")
        link=page.locator(".rdResume")
        expect(link).to_have_attribute("href",f"#/{lesson}/at/work")
        link.click()
        check(2,True)
        expect(node("Lab")).to_be_in_viewport()
        page.goto(base+"/#/"+lesson+"/note")
        expect(page.locator("#note")).to_be_focused()
        expect(page.locator("#note")).to_have_value(draft)
        expect(page.locator("#rdNoteMark")).to_contain_text("2")
        page.locator("#rdNoteMark").click()
        check(2,True)
        expect(node("Lab")).to_be_in_viewport()
    print("PASS mesi lesson bookmarks and note restoration at fault tick=2",flush=True)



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
