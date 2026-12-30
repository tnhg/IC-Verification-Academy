"""GET-only browser validation of the APB UVM predictor replay and integrity gate."""
import argparse
from contextlib import nullcontext
import json
from hashlib import sha256
from pathlib import Path
import re
import sys

sys.dont_write_bytecode=True
ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.path.insert(0,str(ROOT/"tests"))
from journey_ui import Session,site,expect,sync_playwright,urlopen

HOOK="uvm-pred-hook"
CHECK="uvm-pred-check"
# correct choice, first step, total publications, divergent read, RegModel errors
CASES={"normal":(1,5,7,0,0),"busy":(0,6,7,6,1),"quiet":(1,6,7,6,0),
       "alias":(1,1,6,2,1),"reset":(0,9,7,9,1)}


def archive(base,db):
    files={}
    for name in CASES:
        item=db["predScope"][name]
        text=json.load(urlopen(base+"api/text/"+item["key"],timeout=20))["text"].replace("\r\n","\n")
        assert sha256(text.encode()).hexdigest()==item["sha"]
        assert text==(ROOT/"labs/predlab/logs"/(name+".log")).read_text("utf8")
        files[name]=text
    return files


def go(s,slug):
    s.p.goto(s.base+"#/lesson/"+slug)
    s.ready("lesson/"+slug)


def fit(s):
    assert s.p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    wide=s.q("#predScope").evaluate("""e=>[e,...e.querySelectorAll('pre,button,summary,.psFlow,#psTimeline,#psQuiz')]
    .filter(x=>x.clientWidth&&x.scrollWidth>x.clientWidth+1).map(x=>[x.tagName,x.id,x.scrollWidth,x.clientWidth])""")
    assert not wide,(s.w,wide)


def raw(s,rows,section):
    pairs=s.q("#"+section+" [data-pred-line]").evaluate_all("els=>els.map(e=>[+e.dataset.predLine,e.textContent])")
    assert pairs
    for n,shown in pairs:
        assert 1<=n<=len(rows) and shown=="L"+str(n)+" "+rows[n-1],(n,shown)
    return [n for n,_ in pairs]


def inspect(s,files,mode,n):
    root=s.q("#predScope")
    expect(root).to_have_attribute("data-mode",mode)
    expect(root).to_have_attribute("data-step",str(n))
    rows=files[mode].splitlines()
    p=next(i for i,r in enumerate(rows,1) if r.startswith("PRED_PIN ") and f" n={n} " in r)
    end=next(i for i,r in enumerate(rows,1) if r.startswith(f"PRED_AFTER n={n} "))
    start=p-int(n in (1,9))
    assert raw(s,rows,"psRaw")==list(range(start,end+1)),(mode,n)
    pin=dict(re.findall(r"(\w+)=(\w+)",rows[p-1]))
    mirror=rows[end-1].split("after=")[1].upper()
    expect(s.q("#psClock")).to_contain_text(pin["ns"]+" ns")
    expect(s.q("#psDetail")).to_contain_text("0x"+pin["data"].upper())
    expect(s.q("#psDetail")).to_contain_text("0x"+pin["before"].upper())
    expect(s.q("#psDetail .psFlow>div:last-child b")).to_have_text("0x"+mirror)
    assert int(pin["stale"])==int(n==CASES[mode][3])
    expect(s.q(f"[data-pred-step='{n}']")).to_have_attribute("aria-pressed","true")
    assert s.q("#psPrev").is_disabled()==(n==1)
    assert s.q("#psNext").is_disabled()==(n==10)
    fit(s)


def exercise(s,files,slug):
    go(s,slug)
    root=s.q("#predScope")
    expect(root).to_have_attribute("data-state","ready")
    expect(root).to_have_attribute("data-mode","normal" if slug==HOOK else "busy")
    expect(s.q("[data-pred-mode]")).to_have_count(5)
    initial=s.stored()
    for mode,(choice,step,pub,diff,err) in CASES.items():
        s.tap("[data-pred-mode="+mode+"]")
        expect(s.q("#psTimeline")).to_have_count(0)
        if mode=="normal":
            s.tap("#psReveal")
            expect(s.q("#psFeedback")).to_contain_text("实测结论")
        s.tap(f"[data-pred-answer='{1-choice}']")
        expect(s.q("#psFeedback")).to_contain_text("再对照一次")
        s.tap(f"[data-pred-answer='{choice}']")
        expect(s.q("#psFeedback")).to_contain_text("判断正确")
        assert s.q("#psTotals strong").all_text_contents()==[str(pub),str(int(bool(diff))),str(err)]
        expect(s.q("[data-pred-step]")).to_have_count(10)
        s.tap("#psRaw summary")
        s.tap("#psProof summary")
        rows=files[mode].splitlines()
        proof=raw(s,rows,"psProof")
        assert len(proof)==5+int(bool(err)) and proof[-1]==len(rows)
        inspect(s,files,mode,step)
        if mode=="busy":
            expect(s.q("#psRaw")).to_contain_text("L99 UVM_ERROR")
            expect(s.q("#psRaw")).to_contain_text("L101 PRED_HOOK")
        if mode=="quiet":
            expect(s.q("#psDetail")).to_contain_text("已关闭")
            expect(s.q("#psRaw")).not_to_contain_text("UVM_ERROR")
        if s.args.shots and mode in ("normal","busy","quiet"):
            s.q("#psTimeline").screenshot(path=s.args.shots/f"{s.w}-{mode}.png",animations="disabled")
        for n in (range(1,11) if s.w==1440 else (1,5,6,9,10)):
            s.tap(f"[data-pred-step='{n}']")
            inspect(s,files,mode,n)
        s.tap("#psPrev")
        inspect(s,files,mode,9)
        s.tap("#psNext")
        inspect(s,files,mode,10)
        s.tap("#psCross summary")
        expect(s.q("[data-pred-compare]")).to_have_count(5)
        fit(s)
    s.tap("[data-pred-step='6']")
    for name in ("normal","busy","quiet","alias","reset"):
        s.tap("[data-pred-compare="+name+"]")
        inspect(s,files,name,6)
        expect(s.q("#psCross")).to_have_attribute("open","")
    s.href("#psResult a","project/apbsram")
    for key in ("done","wrong","ran","study","predict","checks"):
        assert s.stored()[key]==initial[key],key
    other=CHECK if slug==HOOK else HOOK
    s.tap(f"#psResult a[href='#/lesson/{other}']")
    s.ready("lesson/"+other)
    expect(s.q("#predScope")).to_have_attribute("data-state","ready")
    expect(s.q("#predScope")).to_have_attribute("data-mode","normal" if other==HOOK else "busy")
    expect(s.q("#psTimeline")).to_have_count(0)
    assert not s.errors,s.errors
    print("PASS",s.w,slug,"predictions, report, timeline, same-step comparison and cross-lesson navigation",flush=True)


def corrupt(s,files):
    for name,text in files.items():
        s.p.goto(s.base+"#/home")
        s.ready("home")
        url=s.base+"api/text/"+s.db["predScope"][name]["key"]
        # Keep the parsed event stream intact; only the authenticated archive changed.
        damaged=text.replace("Vivado Simulator v2023.2","Vivado Simulator v2023.1",1)
        assert damaged!=text
        s.p.route(url,lambda r:r.fulfill(json={"text":damaged}),times=1)
        go(s,HOOK)
        expect(s.q("#predScope")).to_have_attribute("data-state","error")
        expect(s.q("#predScope [role=alert]")).to_be_visible()
        expect(s.q("#psModes")).to_have_count(0)
    print("PASS five independently tampered logs blocked",flush=True)


def slow(s,files):
    url=s.base+"api/text/"+s.db["predScope"]["reset"]["key"]
    for success in (False,True):
        s.p.goto(s.base+"#/home")
        s.ready("home")
        pending=[]
        s.p.route(url,lambda r:pending.append(r),times=1)
        go(s,HOOK)
        expect(s.q("#predScope")).to_have_attribute("data-state","loading")
        assert len(pending)==1
        go(s,CHECK)
        root=s.q("#predScope")
        expect(root).to_have_attribute("data-state","ready")
        s.tap("#psReveal")
        s.tap("[data-pred-step='9']")
        pending[0].fulfill(json={"text":files["reset"] if success else "broken"})
        s.p.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        expect(root).to_have_attribute("data-state","ready")
        inspect(s,files,"busy",9)
        assert not s.errors,s.errors
    print("PASS late success and rejection did not replace the next lesson",flush=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--port",type=int)
    ap.add_argument("--shots",type=Path)
    args=ap.parse_args()
    args.preview=None
    if args.shots:args.shots.mkdir(exist_ok=True,parents=True)
    service=nullcontext(f"http://127.0.0.1:{args.port}/") if args.port else site()
    with service as base,sync_playwright() as pw:
        db=json.load(urlopen(base+"api/library",timeout=30))
        files=archive(base,db)
        browser=pw.chromium.launch(channel="chrome")
        for width,slug in ((1440,HOOK),(390,CHECK),(320,HOOK)):
            s=Session(browser,base,db,width,args)
            if width==320:s.tap("#header [data-action=theme]")
            exercise(s,files,slug)
            if width==390:
                corrupt(s,files)
                slow(s,files)
            s.ctx.close()
        browser.close()


if __name__=="__main__":
    main()
