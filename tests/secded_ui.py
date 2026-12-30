"""Browser regression for the SECDED mask sweep and flag replay. Uses a disposable read-only server."""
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
LAB=ROOT/"labs/secded"
ROUTES=("project/secded","lesson/secded-map","lesson/secded-flags")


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
    with tempfile.TemporaryDirectory(prefix="ic-secded-ui-") as cache:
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
    page.locator(f'#main[data-route="{path}"] #secdedLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#secdedLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#secdedLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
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
    item,=[p for p in get(base+"/api/library")["projects"] if p["id"]=="secded"]
    assert item["passed"]==1
    source={s["path"]:s["key"] for s in item["files"]}
    keys=[item["logKey"],source["logs/secded.fault.log"],source["logs/sweep.log"]]
    urls=[base+"/api/text/"+k for k in keys]
    logs=[unpack("logs/"+n).decode() for n in ["secded.log","secded.fault.log","sweep.log"]]
    assert [get(u)["text"] for u in urls]==logs
    for path in ["timeline.sv","sweep.sv","vendor/secded/rtl/secded_sram.sv",
                 "vendor/secded/tb/tb_secded_sram.sv","model.py","logs/synthesis.log"]:
        assert get(base+"/api/text/"+source[path])["text"]==(LAB/path).read_text("utf8")
    traces=[]
    for bug,log in enumerate(logs[:2]):
        lines=log.splitlines()
        events=[]
        for i,line in enumerate(lines):
            if not line.startswith("TRACE "):
                continue
            row=dict(x.split("=") for x in line.split()[1:])
            t=len(events)
            stop=bool(bug and t==13)
            assert int(row["tick"])==t and int(row["ns"])==16+10*t
            assert (row["corr"]!=row["wc"])==stop and row["unc"]==row["wu"] and row["data"]==row["want"]
            assert (row["valid"]=="1")==bool(row["op"]=="read")
            row["excerpt"]="\n".join(f"{n+1}   "+lines[n] for n in range(i,i+(4 if stop else 1)))
            events.append(row)
        assert len(events)==(14 if bug else 20)
        traces.append(events)
    assert traces[0][13]["corr"]=="1" and traces[1][13]["corr"]=="0"
    assert "FATAL: timeline.sv" in traces[1][13]["excerpt"] and traces[1][13]["excerpt"].endswith("EXIT 1")
    assert traces[0][:13]!=[] and all(traces[0][i]["raw"]==traces[1][i]["raw"] for i in range(14))
    return urls,logs,traces


def sweep(raw):
    from itertools import combinations
    positions=[i for i in range(1,39) if i&(i-1)]+[1,2,4,8,16,32,0]
    lines=raw.splitlines()
    assert lines[0]=="addr mask raw data valid corr unc" and len(lines)==12497
    for addr in range(16):
        rows=[]
        for count in (0,1,2):
            for indices in combinations(range(39),count):
                lineno=2+addr*781+len(rows)
                line=lines[lineno-1]
                a,m,c,d,v,f,u=line.split()
                mask=sum(1<<i for i in indices)
                actual=int(c,16)
                syn=0
                for i in indices:
                    syn^=positions[i]
                if not indices:
                    clean=actual
                assert a==f"{addr:x}" and m==f"{mask:010x}" and actual==clean^mask
                assert v=="1" and f==str(int(count==1)) and u==str(int(count==2))
                assert int(d,16)==(actual if count==2 else clean)&0xffffffff
                assert bin(actual).count("1")%2==count%2
                rows.append([m,c.upper(),d.upper(),f,u,f"{syn:06b} = {syn}","奇数 · 失败" if count==1 else "偶数 · 通过",
                             ["无错","单错纠正","双错检出"][count],lines[0]+f"\n{lineno}   "+line])
        assert len(rows)==781
        yield addr,rows


# Use actual button clicks, including bit 38 and all high/low pairs, on every measured address.
VISIT="""(box,addr)=>{
  const get=k=>box.querySelector('#secded'+k);
  const bits=Array.from({length:39},(_,i)=>get('Bit'+i));
  const clear=get('Clear'),select=get('Address'),result=[];
  const fields=['Stored','Data','Corr','Unc','Syndrome','Odd','Decision','Sweep'].map(get);
  select.value=String(addr); select.dispatchEvent(new Event('change',{bubbles:true}));
  if(box.dataset.addr!==String(addr))throw Error('address');
  const capture=()=>{
    result.push([box.dataset.mask,...fields.map(e=>e.textContent)]);
  };
  clear.click(); capture();
  for(const b of bits){b.click();capture();b.click()}
  for(let i=0;i<bits.length;i++){
    bits[i].click();
    for(let j=i+1;j<bits.length;j++){
      bits[j].click();capture();bits[j].click();
    }
    bits[i].click();
  }
  return result;
}"""


def test(page,base,shots):
    urls,logs,traces=data(base)
    node=lambda key:page.locator("#secded"+key)
    box=node("Lab")

    def check(t,bug):
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        last=13 if bug else 19
        stop=bool(bug and t==13)
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==last)
        assert node("Range").get_attribute("max")==str(last)
        assert node("Range").input_value()==str(t)
        row=traces[int(bug)][t]
        assert node("Raw").text_content()==row["excerpt"]
        assert node("Now").text_content()==f"第 {t} / {last} 拍 · {row['ns']} ns"
        assert node("Halt").is_visible()==stop
        assert node("Table").locator("b").all_text_contents()==[row[k].upper() for k in ("want","wc","wu","data","corr","unc")]
        assert node("Table").locator(".scBad").count()==int(stop)
        assert node("Tap").text_content()==row["raw"].upper()
        assert node("Valid").get_attribute("data-valid")==row["valid"]
        assert node("Op").text_content()==dict(read="读取",write="写入",reset="复位",idle="空闲",flip="翻转")[row["op"]]

    def selected(addr,flips):
        mask=sum(1<<bit for bit in flips)
        expect(box).to_have_attribute("data-mask",f"{mask:010x}")
        assert box.get_attribute("data-addr")==str(addr)
        actual=box.locator(".scGrid button").evaluate_all("""buttons=>buttons.map(b=>[
          b.getAttribute('aria-pressed'),b.disabled,b.querySelector('b').textContent])""")
        code=int(node("Stored").text_content(),16)
        assert len(actual)==39
        for i,(pressed,disabled,value) in enumerate(actual):
            assert pressed==str(i in flips).lower() and disabled==(len(flips)==2 and i not in flips)
            assert int(value)==(code>>i)&1

    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        selected(3,[0])
        node("Overall").click()
        selected(3,[38])
        assert node("Stored").text_content()=="6CA5A51234"
        assert node("Syndrome").text_content()=="000000 = 0" and "失败" in node("Odd").text_content()
        assert node("Data").text_content()=="A5A51234" and node("Corr").text_content()=="1"
        node("Bit32").click()
        selected(3,[32,38])
        assert node("Data").text_content()=="A5A51234" and node("Unc").text_content()=="1"
        node("Bit38").click()
        selected(3,[32])
        for name,t,bug in [("Again",5,0),("Double",7,0),("Diff",13,1),("Prev",12,1),
                           ("Next",13,1),("Normal",13,0),("Reset",16,0),("Fault",13,1)]:
            node(name).click()
            check(t,bug)
        assert "276 ns" in node("Halt").inner_text()
    print("PASS secded three routes, high parity bits, blocked third flip, status-only defect and shortcuts",flush=True)
    load(page,base,ROUTES[0])
    for addr,wanted in sweep(logs[2]):
        result=box.evaluate(VISIT,addr)
        assert len(result)==781
        for i,(actual,target) in enumerate(zip(result,wanted)):
            assert actual==target,(addr,i,actual,target)
        selected(addr,[])
        assert node("Written").text_content()==wanted[0][2]
    print("PASS secded all 12,496 on-screen results match the physical sweep, syndrome, flags and source line",flush=True)
    for mode,events in enumerate(traces):
        node("Fault" if mode else "Normal").click()
        for t in range(len(events)):
            node("Range").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(t,mode)
    print("PASS secded 20 normal + 14 negative-control samples match every trace pin, expected value and timestamp",flush=True)

    for width,dark in [(1440,False),(768,True),(390,False),(320,True)]:
        page.set_viewport_size({"width":width,"height":960})
        page.evaluate("dark=>document.documentElement.classList.toggle('dark',dark)",dark)
        node("Address").select_option("3")
        node("One").click()
        node("Bit1").click()
        selected(3,[0,1])
        assert node("Data").text_content()=="A5A51237"
        node("Diff").click()
        check(13,True)
        fit(page)
        if shots:
            node("Lab").screenshot(path=str(shots/f"secded-{width}.png"))
        node("Evidence").locator(":scope>summary").click()
        expect(node("Raw")).to_be_visible()
        expect(node("Sweep")).to_be_visible()
        fit(page)
        node("Evidence").locator(":scope>summary").click()
        node("Normal").click()
        node("Range").focus()
        page.keyboard.press("End")
        check(19,False)
        fit(page)
        node("Fault").click()
        check(13,True)
    print("PASS secded 1440, 768, 390, 320 px, both themes, keyboard and expanded evidence",flush=True)

    page.set_viewport_size({"width":1280,"height":950})
    cases=[(i,"") for i in range(3)]+[(0,logs[1]),(1,logs[0]),(2,logs[1])]
    cases.extend([(0,logs[0].replace("ns=146 ","ns=147 ")),(1,logs[1].replace("got=0","got=1")),
        (1,logs[1].replace("EXIT 1\n","EXIT 0\n")),(2,logs[2].replace("6ca5a51234","2ca5a51234",1)),
        (2,logs[2][:-40]),(0,logs[0].replace("rows=12496","rows=12495",1))])
    for idx,body in cases:
        assert body!=logs[idx]
        # Both the widget and the project's log tab may request the same URL.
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
    print(f"PASS secded {len(cases)} missing, swapped, altered or truncated files rejected and restored",flush=True)


    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("Diff").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="回看总校验 "+lesson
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
    print("PASS secded lesson bookmarks and note restoration at fault tick=13",flush=True)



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
