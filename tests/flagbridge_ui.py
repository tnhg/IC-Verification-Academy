"""Read-only cross-library diagnostics with a private server and fresh Chrome contexts."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright,expect

ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
import server

ROUTE="lesson/job-field-migrate"
FIELDS=("legacy_stamp","explicit_stamp","default_stamp","compare_stamp","copy_stamp","zero_stamp")
MODES=("a31","a31-readme","a31-legacy","v32")
SCENES=("fld-compare","fld-print","fld-pack")
SOURCES=(("flags.svh",28,58),("bridge.sv",37,45),("explicit_pkg.sv",15,19))


def navigate(page,base,route=ROUTE):
    url=base+"/#/"+route
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    page.locator(f'#main[data-route="{route}"]').wait_for()


def fit(page):
    sizes=page.evaluate("""() => {let e=document.querySelector('#flagBridge')
                           return [innerWidth,document.documentElement.scrollWidth,e.clientWidth,e.scrollWidth]}""")
    assert sizes[1]<=sizes[0]+1 and sizes[3]<=sizes[2]+1,sizes


def rows(page):
    return page.locator("#fbTable").evaluate("e=>[...e.children].slice(1).map(x=>[...x.children].slice(1).map(c=>c.textContent))")


def raw(page,data,mode):
    text=page.locator("#fbRaw").text_content()
    for k,lines in zip(("x12",mode),text.split("\n\n")):
        name="logs/"+k+".log"
        first,*rest=lines.splitlines()
        assert first==name and len(rest)>=3
        src=data[name].splitlines()
        for ln in rest:
            label,value=ln.split("  ",1)
            assert value==src[int(label[1:])-1],(k,ln)
    assert text.count("logs/")==2


def verify(page,base,data,width,shots):
    q=page.locator
    navigate(page,base)
    expect(q("#flagBridge")).to_have_attribute("data-state","ready")
    expect(q("#fbKind")).to_have_value("legacy_stamp")
    expect(q("#fbMode")).to_have_value("a31")
    expect(q('#flagBridge a[href="#/project/uvm-spi"]')).to_have_count(1)
    expect(q('#flagBridge a[href="#/lesson/job-field-review"]')).to_have_count(1)
    fit(page)
    if shots:
        shots.mkdir(exist_ok=True,parents=True)
        q("#flagBridge").screenshot(path=str(shots/f"flags-{width}.png"))
    q("#fbEvidence summary").click()
    expect(q("#fbRaw")).to_be_visible()
    for mode in MODES:
        q("#fbMode").select_option(mode)
        q("[data-fb-tab=field]").click()
        compat=mode=="a31-legacy"
        for j,kind in enumerate(FIELDS):
            q("#fbKind").select_option(kind)
            xeq=int(j<2)
            equal=xeq if compat else int(j not in (2,3))
            copied="5A" if compat or j in (1,2,4) else "CC"
            payload=8 if compat or j in (1,2) else 0
            want=[[str(xeq),str(equal)],["5A",copied],["0","4"],["8",str(payload+4)],
                  ["8 位",f"{payload} 位"],["8 位",f"{payload+68} 位"]]
            assert rows(page)==want,(mode,j,rows(page),want)
            assert q("#fbRaw").text_content().count("FB_FLAG kind="+kind+" ")==2
            raw(page,data,mode)
        q("[data-fb-tab=irq]").click()
        for patched in (False,True):
            q("#fbPatch").set_checked(patched)
            for extra in (0,1):
                q("#fbTolerance").select_option(str(extra))
                src=f"{2000001+extra:,}"
                exact=patched or compat
                expect_before=str(1-extra)
                want=[[src,src],[expect_before,expect_before],["1","1"],[src,src if exact else "1"],
                      ["0","0" if exact else f"{2000000+extra:,}"],["1","1" if exact else expect_before],
                      ["是","是" if exact else "否"]]
                assert rows(page)==want,(mode,patched,extra,rows(page))
                raw(page,data,mode)
        fit(page)
        q("[data-fb-tab=replay]").click()
        for j,key in enumerate(SCENES):
            q("#fbCase").select_option(key)
            for fault in (False,True):
                q("#fbFault").set_checked(fault)
                for n in (range(1,6) if width==1440 else (2,3)):
                    q(f'[data-fb-pos="{n}"]').click()
                    same=int(n<=2)
                    err=(2 if j==2 else 3) if fault else 0
                    eq=[same]*3
                    if err==n:
                        eq[j]^=1
                    bits=20 if fault and j==2 else 12
                    want=[[str(v)]*2 for v in (same,*eq)]+[[str(bits),str(bits+4)],
                          ["失配" if n==err else "符合"]*2,[f"第 {err} 次" if err else "无"]*2]
                    assert rows(page)==want,(mode,fault,n,rows(page))
                    raw(page,data,mode)
        fit(page)
    q("#fbEvidence summary").click()
    q("#fbPort summary").click()
    assert q("#fbLint").text_content().count("Member 'big_endian' not found")==2
    fit(page)
    q("#fbChallenge summary").click()
    for choice in ("accept","check"):
        q(f"[data-fb-judge={choice}]").click()
        expect(q("#fbVerdict")).to_have_attribute("data-ok",str(choice=="check").lower())
    for i,(name,a,b) in enumerate(SOURCES):
        q(f'[data-fb-source="{i}"]').click()
        expect(q("#dialog .lit")).to_have_count(b-a+1)
        assert q("#dialog .lit").all_text_contents()==[str(n)+data[name].splitlines()[n-1] for n in range(a,b+1)]
        page.keyboard.press("Escape")
        expect(q("#dialog")).not_to_be_visible()
    fit(page)
    print(f"PASS {width}px: four library comparisons, six policies, four IRQ rows, six regression tracks, source anchors",flush=True)


def corrupted(browser,base,refs,data,errors):
    page=browser.new_page(viewport={"width":320,"height":850})
    page.on("pageerror",lambda e:errors.append(str(e)))
    patch={}
    def intercept(route):
        if route.request.url in patch:
            route.fulfill(json={"text":patch[route.request.url]})
        else:
            route.continue_()
    page.route("**/api/text/**",intercept)
    for name,ref in refs.items():
        patch.clear()
        patch[base+"/api/text/"+ref["key"]]=data[name]+"\n"
        navigate(page,base)
        expect(page.locator("#flagBridge")).to_have_attribute("data-state","error")
        expect(page.locator("#flagBridge [role=alert]")).to_be_visible()
        assert not page.locator("#fbTable,#fbRaw,#flagBridge select").count()
        fit(page)
    patch.clear()
    navigate(page,base)
    expect(page.locator("#flagBridge")).to_have_attribute("data-state","ready")
    page.close()
    print("PASS all 10 changed resources rejected, reloaded clean evidence",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path)
    args=parser.parse_args()
    db,files=server.library()
    refs=db["flagBridge"]
    data={name:files[r["key"]].read_text("utf8") for name,r in refs.items()}
    assert len(data)==10 and all(sha256(s.encode()).hexdigest()==refs[k]["sha"] for k,s in data.items())
    errors,posts=[],[]
    class ReadOnly(server.App):
        def do_POST(self):
            posts.append(self.path)
            self.reply({"error":"Read only"},405)
        def log_message(self,*args):
            pass
    with tempfile.TemporaryDirectory(prefix="ic-migration-") as tmp, server.make_server(0,Path(tmp)) as srv:
        srv.RequestHandlerClass=ReadOnly
        base=f"http://127.0.0.1:{srv.server_port}"
        worker=threading.Thread(target=srv.serve_forever,daemon=True)
        worker.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel="chrome")
                for width in (320,390,1440):
                    page=browser.new_page(viewport={"width":width,"height":900})
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.set_default_timeout(12000)
                    if width==390:
                        navigate(page,base,"home")
                        page.get_by_role("button",name="深色模式").click()
                    verify(page,base,data,width,args.shots)
                    page.close()
                corrupted(browser,base,refs,data,errors)
                browser.close()
                assert not errors and not posts and not srv.batches.history(),(errors,posts)
        finally:
            srv.shutdown()
            worker.join(5)
    print("PASS flagbridge UI, no writes or simulation requests")


if __name__=="__main__":
    main()
