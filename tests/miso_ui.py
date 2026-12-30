"""Browser regression for the XSim four-state SPI observations. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/exercises"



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
    with tempfile.TemporaryDirectory(prefix="ic-miso-ui-") as cache:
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


def load(page,base,key,fail=False):
    path="lesson/sv-miso-"+key
    url=base+"/#/"+path
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    state="error" if fail else "ready"
    box=page.locator("#misoLab")
    page.locator(f'#main[data-route="{path}"] #misoLab[data-mode={key}][data-state={state}]').wait_for()
    assert box.count()==1
    return box


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#misoLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 &&
      !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def logs(base):
    records={}
    all_items=get(base+"/api/library")["exercises"]
    for mode in ("release","share"):
        item,=[e for e in all_items if e["id"]=="miso-"+mode]
        assert item["lesson"]=="sv-miso-"+mode
        urls={}
        for name,pointer,stamp in (("file","key","sourceSha"),("log","logKey","logSha")):
            raw=(LAB/item[name]).read_bytes()
            assert sha256(raw).hexdigest()==item[stamp]
            urls[name]=base+"/api/text/"+item[pointer]
            assert get(urls[name])["text"]==raw.decode("utf8")
        lines=raw.decode("utf8").splitlines()
        assert lines.count(item["result"])==1
        cases=[]
        for no,line in enumerate(lines,1):
            if not line.startswith(("OBS ","BIT ","HANDOFF ")):
                continue
            tag,*fields=line.split()
            info=dict(pair.split("=")for pair in fields)
            pin=info["pin"]
            if tag=="OBS":
                assert mode=="release"
                seen,want=info["seen"],info["want"]
                raw_pins=[pin,seen,want]
                resolved=raw_pins
                guess=info["bits"]
                assert guess==seen.replace("z","0")+want.replace("z","0")
                assert info["strict"]==str(int(seen!=want))
                answers=[info["neq"]=="1",guess[0]!=guess[1],info["strict"]=="1"]
            else:
                assert mode=="share"
                bus,peer=info["bus"],info["peer"]
                guess=bus.upper()
                raw_pins=[pin,peer,"?"]
                resolved=[pin,peer,bus]
                if tag=="BIT":
                    expected=str(0xb5>>int(info["pos"])&1)
                    assert pin==expected and info["bit"]==bus.replace("x","0")
                    answers=[peer!="z",bus!=expected,info["bit"]!=expected]
                else:
                    assert pin=="z" and peer==bus=="1"
                    answers=[pin=="z",peer!="z",bus=="z"]
            cases.append(dict(ns=info["ns"],before=[v.upper()for v in raw_pins],
                              after=[v.upper()for v in resolved],guess=guess,answers=answers,raw=f"L{no}  {line}"))
        actual=[sum(int(r["answers"][k]) for r in cases[:8]) for k in range(3)]
        assert len(cases)==(6 if mode=="release" else 9)
        assert actual==([0,1,2] if mode=="release" else [4,2,1])
        records[mode]=(urls,raw,cases)
    return records


def exhaustive(box,cases):
    result=box.evaluate("""(box,cases)=>{
      const el=k=>box.querySelector('#miso'+k)
      const click=k=>{const b=el(k); if(!b||b.disabled)throw Error(k); b.click()}
      const need=(ok,msg)=>{if(!ok)throw Error(box.dataset.ns+' '+msg)}
      let values=0,masks=0
      const pins=()=>[...el('Signals').querySelectorAll('b')].map(b=>b.textContent).join()
      for(const [i,c] of cases.entries()){
        click('Time'+i)
        need(box.dataset.ns===c.ns&&pins()===c.before.join(),'wrong raw signals')
        need(box.dataset.phase==='sample'&&el('Second').hidden&&!el('Raw').textContent,'answer leaked')
        need(!box.textContent.includes('RESULT'),'total leaked')
        need(el('Prev').disabled===(i===0)&&el('Next').disabled===(i===cases.length-1),'bounds')
        for(const b of el('Options').querySelectorAll('button')){
          b.click()
          const wanted=b.dataset.value===c.guess
          need(el('Second').hidden!==wanted && el('Hint').textContent.length,'wrong first choice')
          need(pins()===(wanted?c.after:c.before).join(),'conversion mismatch')
          values++
        }
        click('Pick'+c.guess)
        need(el('Check').disabled&&box.dataset.phase==='judge','partial verdict')
        for(let mask=0;mask<8;mask++){
          const hits=[]
          for(let j=0;j<3;j++){
            const answer=!!(mask&(1<<j))
            click((answer?'Yes':'No')+j)
            hits.push(answer===c.answers[j])
          }
          click('Check')
          const pass=hits.every(Boolean)
          need(box.dataset.phase===(pass?'done':'judge'),'wrong verdict '+mask)
          need(el('Evidence').hidden!==pass,'evidence unguarded')
          need(el('Raw').textContent===(pass?c.raw:''),'wrong row')
          for(const [j,test] of [...el('Tests').children].entries()){
            need(test.dataset.hit===String(hits[j]),'criterion '+j)
            need(test.querySelector('small').textContent.length>6,'no feedback')
          }
          masks++
        }
        c.answers.forEach((v,j)=>click((v?'Yes':'No')+j))
        click('Check')
        need(el('Raw').textContent===c.raw,'line number')
        if(i>0){
          click('Prev')
          need(el('Raw').textContent===cases[i-1].raw,'lost earlier choice')
          click('Next')
          need(el('Raw').textContent===c.raw,'lost later choice')
        }
      }
      need(el('Advance').hidden,'all rows completed')
      click('Again')
      need(box.dataset.phase==='sample'&&!el('Raw').textContent,'reset')
      return [values,masks]
    }""",cases)
    assert result==[4*len(cases),8*len(cases)]


def test(page,base,shots):
    data=logs(base)
    for mode,(_,_,cases) in data.items():
        box=load(page,base,mode)
        expect(box).to_have_attribute("data-ns","1401" if mode=="release" else "841")
        exhaustive(box,cases)
    print("PASS miso 6 release samples + 8 read bits + 1 handoff | 60 conversions, 120 checker combinations, exact rows",flush=True)
    for width in (1280,768,390,320):
        page.set_viewport_size({"width":width,"height":930})
        for mode,(_,_,cases) in data.items():
            box=load(page,base,mode)
            node=lambda key:page.locator("#miso"+key)
            if width==390 and mode=="release":
                page.get_by_role("button",name="深色模式").click()
            case=cases[3 if mode=="release" else 2]
            fit(page)
            box.locator(f"[data-time='{case['ns']}']").click()
            assert "RESULT" not in box.text_content()
            node("Pick"+case["guess"]).click()
            expect(node("Check")).to_be_disabled()
            fit(page)
            for j,v in enumerate(case["answers"]):
                node(("Yes" if v else "No")+str(j)).click()
            node("Check").click()
            expect(box).to_have_attribute("data-phase","done")
            node("Evidence").locator("summary").click()
            assert node("Raw").inner_text()==case["raw"]
            fit(page)
            if shots:
                box.screenshot(path=shots/f"miso-{mode}-{width}.png")
            node("Advance").click()
            expect(box).to_have_attribute("data-phase","sample")
            expect(node("Current")).to_be_in_viewport()
            node("Prev").click()
            expect(box).to_have_attribute("data-phase","done")
            node("Prev").click()
            expect(box).to_have_attribute("data-phase","sample")
            node("Next").press("Enter")
            expect(box).to_have_attribute("data-phase","done")
            node("Again").click()
            expect(box).to_have_attribute("data-phase","sample")
            assert node("Raw").text_content()==""
    print("PASS miso 1280/768/390/320, dark mode, keyboard, disclosure, navigation and reset",flush=True)
    for mode,(urls,raw,cases) in data.items():
        for key,body in (("file",""),("log",raw.decode()[:-22]),
                         ("log",raw.decode().replace("ns=1411 ","ns=1422 ",1)),
                         ("log",data["share" if mode=="release" else "release"][1].decode())):
            hits=[]
            def bad(route):
                hits.append(route.request.url)
                route.fulfill(json={"text":body})
            page.route(urls[key],bad)
            try:
                box=load(page,base,mode,True)
                assert hits and box.locator("button,pre").count()==0
                expect(box.get_by_role("alert")).to_be_visible()
            finally:
                page.unroute(urls[key],bad)
        load(page,base,mode)
    print("PASS miso 8 missing, edited, swapped and truncated inputs rejected, intact archives restored",flush=True)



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
        page.set_default_timeout(15000)
        try:
            test(page,base,args.shots)
            assert not errors,errors
        finally:
            browser.close()


if __name__=="__main__":
    main()
