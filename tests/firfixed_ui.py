"""Browser regression for the XSim signed FIR boundary exercises. Uses a disposable read-only server."""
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
    with tempfile.TemporaryDirectory(prefix="ic-fir-fixed-ui-") as cache:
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
    path="lesson/sv-fir-"+key
    url=base+"/#/"+path
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    state="error" if fail else "ready"
    box=page.locator("#firFixedLab")
    page.locator(f'#main[data-route="{path}"] #firFixedLab[data-mode={key}][data-state={state}]').wait_for()
    assert box.count()==1
    return box


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#firFixedLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
      e=>e.clientWidth>1 && e.scrollWidth>e.clientWidth+2 &&
      !['auto','scroll'].includes(getComputedStyle(e).overflowX)).map(e=>[e.tagName,e.id,e.scrollWidth,e.clientWidth])""")
    assert not clipped,(page.viewport_size,clipped)


def logs(base):
    records={}
    all_items=get(base+"/api/library")["exercises"]
    for mode in ("floor","rails"):
        item,=[e for e in all_items if e["id"]=="fir-"+mode]
        assert item["lesson"]=="sv-fir-"+mode
        urls={}
        for name,pointer,stamp in (("file","key","sourceSha"),("log","logKey","logSha")):
            raw=(LAB/item[name]).read_bytes()
            assert sha256(raw).hexdigest()==item[stamp]
            urls[name]=base+"/api/text/"+item[pointer]
            assert get(urls[name])["text"]==raw.decode("utf8")
        lines=raw.decode("utf8").splitlines()
        assert lines.count(item["result"])==1
        cases=[]
        def fields(line):
            return dict(x.split("=")for x in line.split()[1:])
        for no,line in enumerate(lines,1):
            if line.startswith("POINT ")and mode=="floor":
                f=fields(line)
                v=int(f["w"])
                w=sum(x*c for x,c in zip(map(int,f["taps"].split(",")),(1,3,3,1)))
                assert v==w and int(f["raw"])==v*4096
                assert int(f["shift"])==v//8 and int(f["div"])==int(v/8)
                answer=0 if v<0 and v%8 else 1
                shown=[v/8,v//8,int(v/8)]
                evidence=f"{no}  {line}"
            elif line.startswith("STAGE ")and mode=="rails":
                f=fields(line)
                g=fields(lines[no])
                v=int(f["x"])
                assert v==int(g["y"]) and int(f["k"])==int(g["k"]) and int(g["ns"])-int(f["ns"])==19
                assert int(g["raw"])==32768*v and int(f["sum"])==v*8
                assert int(g["wide"])==2*v and int(g["late"])==((2*v+32768)%65536-32768)
                assert int(g["sat"])==max(-32768,min(32767,2*v))
                answer=0 if v< -16384 else 2 if v>16383 else 1
                shown=[int(g[k]) for k in ("wide","late","sat")]
                evidence=f"{no}  {line}\n{no+1}  {lines[no]}"
            else:
                continue
            cases.append(dict(value=v,answer=answer,shown=shown,evidence=evidence))
        assert len(cases)==(21 if mode=="floor"else 13)
        records[mode]=(urls,raw,cases)
    return records


def exhaustive(box,cases,mode):
    # Exercise all three predictions on every measured point, verify displayed evidence.
    tested=box.evaluate("""(root,cases)=>{
      const node=k=>root.querySelector('#firFixed'+k),pick=i=>node('Pick'+i).click()
      const need=(cond,msg)=>{if(!cond)throw Error(msg)}
      const step=node('Point'),floor=root.dataset.mode==='floor'
      need(step.options.length===cases.length,'option list')
      let total=0
      for(const [j,c] of cases.entries()){
        step.value=j
        step.dispatchEvent(new Event('change',{bubbles:true}))
        need(+root.dataset.value===c.value,'point value')
        need(node('Result').hidden&&!node('Trace').textContent,'early reveal')
        need(node('Prev').disabled===(j===0)&&node('Next').disabled===(j===cases.length-1),'boundary')
        for(let i=0;i<3;i++){
          pick(i)
          const ok=i===c.answer
          need(root.dataset.solved===String(ok)&&node('Result').hidden!==ok,'verdict')
          need(node('Hint').textContent.length>2,'no feedback')
          need(node('Trace').textContent===(ok?c.evidence:''),'source excerpt')
          need(!root.textContent.includes('RESULT '),'spoiler')
          if(ok){
            const given=[...node('Values').querySelectorAll('strong')].map(e=>+e.textContent)
            need(JSON.stringify(given)===JSON.stringify(c.shown),'displayed values')
            if(floor){
              const mark=node('Plot').querySelector('i').style.left
              need(parseFloat(mark)===((c.value%8+8)%8)*12.5,'number line')
            }else{
              const span=node('Plot').querySelector('.fxBits')
              const raw=(c.value*2+131072)%131072
              need(span.textContent===raw.toString(2).padStart(17,'0'),'sign guard')
            }
          }
          total++
        }
        pick(c.answer)
      }
      need(node('Count').textContent.includes(cases.length+' / '+cases.length),'count')
      node('Again').click()
      need(node('Result').hidden&&!node('Trace').textContent,'clear')
      return total
    }""",cases)
    assert tested==len(cases)*3,mode


def test(page,base,shots):
    records=logs(base)
    for mode,(_,_,cases) in records.items():
        box=load(page,base,mode)
        assert box.get_attribute("data-value")==("-7"if mode=="floor" else "16383")
        exhaustive(box,cases,mode)
    print("PASS firfixed 21 weighted sums, 13 steady outputs, 102 predictions, exact excerpts and binary/axis views",flush=True)
    for width in (1280,768,390,320):
        page.set_viewport_size({"width":width,"height":930})
        for mode,(_,_,cases) in records.items():
            box=load(page,base,mode)
            node=lambda key:page.locator("#firFixed"+key)
            if width==390 and mode=="floor":
                page.get_by_role("button",name="深色模式").click()
            fit(page)
            for at in [0,len(cases)-1,1 if mode=="floor" else 2]:
                case=cases[at]
                node("Point").select_option(str(at))
                node("Pick"+str(case["answer"])).press("Enter")
                expect(box).to_have_attribute("data-solved","true")
                node("Details").locator("summary").click()
                assert node("Trace").inner_text()==case["evidence"]
                fit(page)
            if shots:
                box.screenshot(path=shots/f"firfixed-{mode}-{width}.png")
            node("Next").click()
            expect(box).to_have_attribute("data-solved","false")
            node("Prev").click()
            expect(box).to_have_attribute("data-solved","true")
            node("Again").click()
            expect(box).to_have_attribute("data-solved","false")
            expect(node("Pick0")).to_be_focused()
            assert not node("Trace").text_content()
    print("PASS firfixed widths 1280/768/390/320, dark mode, keyboard, controls and reset",flush=True)
    for mode,(urls,raw,_) in records.items():
        needle="w=-9 taps" if mode=="floor" else "a=-32770 b="
        for key,body in (("file",""),("log",raw.decode()[:-22]),
                         ("log",raw.decode().replace(needle,"altered",1)),
                         ("log",records["rails" if mode=="floor" else "floor"][1].decode())):
            hits=[]
            def bad(route):
                hits.append(route.request.url)
                route.fulfill(json={"text":body})
            page.route(urls[key],bad)
            try:
                box=load(page,base,mode,True)
                assert hits and box.locator("button,select,pre").count()==0
                expect(box.get_by_role("alert")).to_be_visible()
            finally:
                page.unroute(urls[key],bad)
        load(page,base,mode)
    print("PASS firfixed 8 missing, truncated, changed or swapped inputs refused and intact records recovered",flush=True)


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
