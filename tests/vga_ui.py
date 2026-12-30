"""Browser regression for the VGA frames and pin replay. Uses a disposable read-only server."""
import argparse
from contextlib import contextmanager
import json
from hashlib import sha256
from zipfile import ZipFile
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

sys.dont_write_bytecode=True
ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").exists())
LAB=ROOT/"labs/vga"
ROUTES=("project/vga","lesson/vga-raster","lesson/vga-tear")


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
    with tempfile.TemporaryDirectory(prefix="ic-vga-ui-") as cache:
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
    page.locator(f'#main[data-route="{path}"] #vgaLab[data-state={state}]').wait_for(timeout=12000)
    assert page.locator("#vgaLab").count()==1


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    clipped=page.locator("#vgaLab").evaluate("""box=>[...box.querySelectorAll('*')].filter(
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
    item,=[p for p in get(base+"/api/library")["projects"] if p["id"]=="vga"]
    assert item["passed"]==1
    source={s["path"]:s["key"] for s in item["files"]}
    names=["vga.log","vga.fault.log","vga.frames.json","vga.fault.frames.json"]
    keys=[item["logKey"]]+[source["logs/"+n] for n in names[1:]]
    urls=[base+"/api/text/"+k for k in keys]
    logs=[unpack("logs/"+n).decode() for n in names]
    assert [get(u)["text"] for u in urls]==logs
    for path in ["probe.v","vendor/vga/rtl/vga_top.v","vendor/vga/sim/vga_top_tb.v","logs/language.log"]:
        assert get(base+"/api/text/"+source[path])["text"]==(LAB/path).read_text("utf8")
    traces=[]
    for bug,log in enumerate(logs[:2]):
        lines=log.splitlines()
        events=[]
        for i,line in enumerate(lines):
            if not line.startswith("TRACE "):
                continue
            row=dict(x.split("=") for x in line.split()[1:])
            f,x,y,t,ns=(int(row[k]) for k in ("frame","x","y","tick","ns"))
            stop=bool(bug and t==4)
            assert t==len(events) and ns==80+40*(x+800*(y+525*f))
            assert (row["rgb"]!=row["expected"])==stop
            assert row["hs"]==str(int(not 656<=x<752)) and row["vs"]==str(int(not 490<=y<492))
            assert row["active"]==str(int(x<640 and y<480))
            row["excerpt"]="\n".join(f"{n+1}   "+lines[n] for n in range(i,i+(4 if stop else 1)))
            events.append(row)
        assert len(events)==(5 if bug else 28)
        traces.append(events)
    assert traces[0][4]["rgb"]=="fc" and traces[1][4]["rgb"]=="ff"
    assert "FATAL: probe.v" in traces[1][4]["excerpt"] and traces[1][4]["excerpt"].endswith("EXIT 1")
    return urls,logs,traces


def frames(logs):
    """Recompute every browser RGB byte directly from both PPM archives."""
    import io
    table={f"{(i>>5)*255//7} {((i>>2)&7)*255//7} {(i&3)*85}".encode():i for i in range(256)}
    color=[bytes(map(int,p.split())) for p in table]
    expected=[]
    for mode,suffix in enumerate(["",".fault"]):
        path="logs/vga"+suffix+".frames.zip"
        archive=unpack(path)
        assert "sha256="+digest(archive) in logs[mode]
        meta=json.loads(logs[mode+2])
        assert meta["mode"]==("fault" if mode else "normal")
        assert meta["differences"]==(991863 if mode else 0)
        images=[]
        with ZipFile(io.BytesIO(archive)) as z:
            assert z.namelist()==[f"pattern_{k}.ppm" for k in range(8)]
            for k,name in enumerate(z.namelist()):
                info=meta["frames"][k]
                ppm=z.read(name)
                stamp=digest(ppm)
                assert info["pattern"]==k and stamp==info["sha256"] and "sha256="+stamp in logs[mode]
                p3,size,maxval,body=ppm.split(b"\n",3)
                assert (p3,size,maxval)==(b"P3",b"640 480",b"255")
                pixels=bytes(map(table.__getitem__,body.splitlines()))
                assert len(pixels)==640*480
                assert pixels==b"".join(bytes.fromhex(meta["rows"][r]) for r in info["rows"])
                rgb=digest(b"".join(map(color.__getitem__,pixels)))
                images.append((pixels,rgb,stamp))
                if mode==0:
                    assert not info["differences"] and info["first"] is None
                else:
                    clean=expected[0][k][0]
                    diff=sum(a!=b for a,b in zip(clean,pixels))
                    at=next(i for i,(a,b) in enumerate(zip(clean,pixels)) if a!=b)
                    x,y=at%640,at//640
                    assert info["first"]==[x,y,pixels[at],clean[at]]
                    assert info["differences"]==diff
                    assert (x,y,diff)==[(3,240,140797),(32,240,123723),(3,240,76784),
                        (32,240,76800),(1,241,151368),(3,240,153597),(3,240,153597),(3,240,115197)][k]
        expected.append(images)
    return expected


CANVAS_DIGEST="""async c=>{
    if(c.width!==640||c.height!==480)throw Error('canvas size');
    const rgba=c.getContext('2d').getImageData(0,0,640,480).data;
    const rgb=new Uint8Array(640*480*3);
    for(let i=0,j=0;i<rgba.length;i+=4){
        if(rgba[i+3]!==255)throw Error('nonopaque');
        rgb[j++]=rgba[i]; rgb[j++]=rgba[i+1]; rgb[j++]=rgba[i+2];
    }
    const sha=await crypto.subtle.digest('SHA-256',rgb);
    return Array.from(new Uint8Array(sha),v=>v.toString(16).padStart(2,'0')).join('');
}"""


def test(page,base,shots):
    urls,logs,traces=data(base)
    expected=frames(logs)
    metadata=json.loads(logs[3])["frames"]
    node=lambda name:page.locator("#vga"+name)
    box=node("Lab")
    def check(t,bug):
        expect(box).to_have_attribute("data-tick",str(t))
        expect(box).to_have_attribute("data-mode","fault" if bug else "normal")
        last=4 if bug else 27
        stop=bool(bug and t==4)
        assert node("Prev").is_disabled()==(t==0)
        assert node("Next").is_disabled()==(t==last)
        assert node("Range").get_attribute("max")==str(last)
        assert node("Range").input_value()==str(t)
        row=traces[int(bug)][t]
        assert node("Raw").text_content()==row["excerpt"]
        assert node("Now").text_content()==f"停点 {t} / {last} · {row['ns']} ns"
        assert node("Halt").is_visible()==stop
        assert node("Pins").locator("b").all_text_contents()==[row["frame"],row["x"]+", "+row["y"],
            row["sw"],row["expected"].upper(),row["rgb"].upper()]
        assert node("Pins").locator(".vgBad").count()==int(stop)
        assert node("Window").text_content()==("可见区" if row["active"]=="1" else "消隐区")+f" · 行同步 hs={row['hs']} · 场同步 vs={row['vs']}"

    def point(k,x,y):
        assert [box.get_attribute("data-"+i) for i in ("pattern","x","y")]==list(map(str,(k,x,y)))
        assert node("X").input_value()==str(x) and node("Y").input_value()==str(y)
        a,b=[images[k][0][x+640*y] for images in expected]
        assert node("GoodHex").text_content()==f"{a:02X}" and node("BadHex").text_content()==f"{b:02X}"
        assert node("Compare").get_attribute("data-different")==str(a!=b).lower()
        assert f"({x}, {y})" in node("Compare").text_content()
        for name in ("Good","Bad"):
            delta=node(name).evaluate("""(c,[x,y])=>{
              const r=c.getBoundingClientRect(),s=c.nextElementSibling.getBoundingClientRect();
              return Math.max(Math.abs(s.left+s.width/2-r.left-(x+.5)*r.width/640),
                Math.abs(s.top+s.height/2-r.top-(y+.5)*r.height/480));
            }""",[x,y])
            assert delta<1,delta

    def locate(k,x,y):
        node("X").fill(str(x))
        node("Y").fill(str(y))
        node("Pick").click()
        point(k,x,y)

    for path in ROUTES:
        load(page,base,path)
        check(0,False)
        point(0,3,240)
        for name,t,bug in [("Diff",4,1),("Prev",3,1),("Next",4,1),("Normal",4,0),
                           ("White",19,0),("Grid",25,0),("Fault",4,1)]:
            node(name).click()
            check(t,bug)
        assert "另一场仿真" in node("Halt").inner_text()
    print("PASS vga three routes, first fault, halt, white and checkerboard shortcuts",flush=True)
    load(page,base,ROUTES[0])
    for k,info in enumerate(metadata):
        node("Pattern").select_option(str(k))
        x,y=info["first"][:2]
        point(k,x,y)
        assert f"{info['differences']:,}" in node("Count").text_content()
        for i,name in enumerate(("Good","Bad")):
            _,rgb,stamp=expected[i][k]
            assert node(name).evaluate(CANVAS_DIGEST)==rgb,(name,k)
            assert stamp in node("FrameInfo").text_content()
        locate(k,0,0)
        locate(k,639,479)
        if k==4:
            for xy in [(3,240),(0,241),(1,241)]:
                locate(k,*xy)
            assert "下一行" in node("Transition").text_content()
        node("First").click()
        point(k,x,y)
    for which,value in [("X","640"),("Y","-1"),("X","1.5"),("Y","")]:
        node(which).fill(value)
        node("Pick").click()
        assert node(which).evaluate("e=>!e.checkValidity()")
        assert box.get_attribute("data-x")=="3" and box.get_attribute("data-y")=="240"
        node("First").click()
    print("PASS vga 16 PPM hashes and canvas RGB hashes, 4,915,200 pixels, all first differences and coordinate limits",flush=True)

    for mode,events in enumerate(traces):
        node("Fault" if mode else "Normal").click()
        for t in range(len(events)):
            node("Range").evaluate("(e,t)=>{e.value=t;e.dispatchEvent(new Event('input',{bubbles:true}))}",t)
            check(t,mode)
    print("PASS vga all 28 normal and 5 fault stops match logged pins, visibility, timestamps, alert and raw text",flush=True)

    for width,dark in [(1440,False),(768,True),(390,False),(320,True)]:
        page.set_viewport_size({"width":width,"height":960})
        page.evaluate("dark=>document.documentElement.classList.toggle('dark',dark)",dark)
        node("Pattern").select_option("4")
        node("First").click()
        point(4,1,241)
        node("Diff").click()
        check(4,True)
        fit(page)
        if shots:
            node("Lab").screenshot(path=str(shots/f"vga-{width}.png"))
        for name in ["Good","Bad"]:
            node(name).evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            r=node(name).bounding_box()
            px,py=round(r["x"]+.38*r["width"]),round(r["y"]+.73*r["height"])
            page.mouse.click(px,py)
            point(4,int((px-r["x"])/r["width"]*640),int((py-r["y"])/r["height"]*480))
        for name in ["Provenance","Evidence"]:
            node(name).locator(":scope>summary").click()
        expect(node("Raw")).to_be_visible()
        expect(node("FrameInfo")).to_be_visible()
        fit(page)
        for name in ["Provenance","Evidence"]:
            node(name).locator(":scope>summary").click()
        node("Normal").click()
        node("Range").focus()
        page.keyboard.press("End")
        check(27,False)
        fit(page)
        node("Fault").click()
        check(4,True)
    print("PASS vga 1440, 768, 390, 320 px, both themes, click mapping, keyboard and expanded provenance",flush=True)

    page.set_viewport_size({"width":1280,"height":950})
    altered=json.loads(logs[2])
    altered["rows"][0]="00"+altered["rows"][0][2:]
    assert altered!=json.loads(logs[2])
    cases=[(i,"") for i in range(4)]+[(i,logs[i^1]) for i in range(4)]
    cases.extend([(0,logs[0].replace("ns=3280","ns=3281")),(1,logs[1].replace("actual=ff","actual=fc")),
        (1,logs[1].replace("EXIT 1\n","EXIT 0\n")),(2,json.dumps(altered,separators=(",",":"))+"\n"),
        (3,logs[3].replace('"differences":991863','"differences":991862')),(3,logs[3][:-300])])
    for idx,body in cases:
        assert body!=logs[idx]
        page.route(urls[idx],lambda r:r.fulfill(json={"text":body}),times=1)
        load(page,base,ROUTES[0],True)
        expect(node("Lab").locator("[role=alert]")).to_be_visible()
        assert node("Lab").locator("button,input,select,canvas").count()==0
    load(page,base,ROUTES[0])
    check(0,False)
    print(f"PASS vga {len(cases)} missing, swapped, altered or truncated files rejected and restored",flush=True)


    for width,lesson in [(1280,ROUTES[1]),(320,ROUTES[2])]:
        page.set_viewport_size({"width":width,"height":930})
        load(page,base,lesson)
        node("Diff").click()
        node("Explain").evaluate("e=>e.scrollIntoView({block:'center'})")
        page.locator("#rdToNote").click()
        expect(page.locator("#note")).to_be_focused()
        draft="回看撕裂 "+lesson
        page.locator("#note").fill(draft)
        page.goto(base+"/#/home")
        link=page.locator(".rdResume")
        expect(link).to_have_attribute("href",f"#/{lesson}/at/work")
        link.click()
        check(4,True)
        expect(node("Lab")).to_be_in_viewport()
        page.goto(base+"/#/"+lesson+"/note")
        expect(page.locator("#note")).to_be_focused()
        expect(page.locator("#note")).to_have_value(draft)
        expect(page.locator("#rdNoteMark")).to_contain_text("4")
        page.locator("#rdNoteMark").click()
        check(4,True)
        expect(node("Lab")).to_be_in_viewport()
    print("PASS vga lesson bookmarks and note restoration at fault tick=4",flush=True)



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
