"""SPI IRQ timing boundary: disposable read-only course server and private Chrome."""
import argparse
import hashlib
from pathlib import Path
import re
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT = next(d for d in Path(__file__).resolve().parents if (d/"server.py").is_file())
sys.dont_write_bytecode = True
sys.path.insert(0,str(ROOT))
import server

def navigate(page, base, route):
    url = base + "/#/" + route
    if url == page.url:
        page.reload()
    else:
        page.goto(url)
    page.locator(f'#main[data-route="{route}"]').wait_for()


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (page.url,page.viewport_size)
    assert page.locator("#irqLab").evaluate("n=>n.scrollWidth<=n.clientWidth+1")


ROUTE = "lesson/job-field-review"
ANCHORS = {"irqProbe":("key",36,50),"irqSource":("sourceKey",27,47),
           "irqPackage":("packageKey",2,10),"irqMonitor":("monitorKey",26,43)}
# Explicit signed offsets in ps, in the original predictor-to-monitor orientation.
DELTA = [0,1999999,2000000,2000001,-1999999,-2000000,-2000001,0,0,0,1500000,34000,-1980000]


def frame(page,n,logs):
    q = page.locator
    expect(q("#irqLab")).to_have_attribute("data-step",str(n))
    expect(q("#irqCase")).to_have_value(str(n))
    assert q("#irqPrev").is_disabled()==(n==1) and q("#irqNext").is_disabled()==(n==13)
    delta = DELTA[n-1]
    pred = {12:156751000,13:181785000}.get(n,10000000)
    left = 1000000 if n==11 else 2000000
    before = "01" if n==13 else "10"
    after = {8:"00",9:"11",10:"01",13:"01"}.get(n,"10")
    actual = pred + delta
    expect(q(".iqDelta b")).to_have_text(f"{'+' if delta>0 else ''}{delta:,} ps")
    assert q(".iqValues b").all_text_contents()==[f"{pred:,} ps",f"{actual:,} ps"]
    assert q(".iqValues small").all_text_contents()==[
        "预测 · 标志 "+before,f"容差 {left:,} ps","监测 · 标志 "+after,"容差 2,000,000 ps"]
    raw = []
    for j,lines in enumerate(logs):
        records = [f"L{i}  {line}" for i,line in enumerate(lines,1) if
                   line.startswith(("IRQ_UNITS ",f"IRQ_INPUT id={n} ",f"IRQ_RESULT id={n} ","IRQ_TOTAL "))]
        assert len(records)==4 and f"pred_ps={pred} actual_ps={actual}" in records[1]
        raw.append(("注错" if j else "原版")+"\n"+"\n".join(records))
    assert q("#irqRaw").text_content()=="\n\n".join(raw)
    expect(q(".iqTable")).to_have_count(2)
    def label(ok):
        return "1 · 通过" if ok else "0 · 失败"
    for j,(tol,diff) in enumerate(((left,delta),(2000000,-delta))):
        normal = abs(diff)<=tol and before==after
        fault = normal and diff!=tol
        count = str(int(before!=after))
        assert q(".iqTable").nth(j).locator("b").all_text_contents()==[
            label(normal),label(normal),label(normal),label(fault),label(normal),label(fault),count,count]
        assert q(".iqTable").nth(j).locator(".iqBad").count()==(0 if normal==fault else 2)
    assert q("#irqWhy").inner_text().strip()
    fit(page)


def verify_page(page,base,irq,files,logs,width,shots):
    navigate(page,base,ROUTE)
    q = page.locator
    expect(q("#irqLab")).to_have_attribute("data-state","ready")
    expect(q("#irqCase option")).to_have_count(13)
    expect(q('#irqLab a[href="#/project/uvm-spi"]')).to_have_count(1)
    frame(page,3,logs)
    for key,n in (("irqNext",4),("irqPrev",3)):
        q("#"+key).click()
        frame(page,n,logs)
    for n in (6,11,13,3):
        q(f'[data-irq-step="{n}"]').click()
        frame(page,n,logs)
    if shots:
        shots.mkdir(parents=True,exist_ok=True)
        q("#irqLab").screenshot(path=str(shots/f"irq-{width}.png"))
    q("#irqEvidence summary").click()
    expect(q("#irqRaw")).to_be_visible()
    for n in range(1,14):
        q("#irqCase").select_option(str(n))
        frame(page,n,logs)
    q("#irqChallenge summary").click()
    for key in ("yes","no"):
        q(f'[data-irq-answer="{key}"]').click()
        expect(q("#irqFeedback")).to_have_attribute("data-ok",str(key=="no").lower())
        frame(page,4,logs)
    for button,(key,start,end) in ANCHORS.items():
        lines = files[irq[key]].read_text(encoding="utf8").splitlines()
        q("#"+button).click()
        expect(q("#dialog .lit")).to_have_count(end-start+1)
        assert q("#dialog .lit").all_text_contents()==[str(n)+lines[n-1] for n in range(start,end+1)]
        page.keyboard.press("Escape")
        expect(q("#dialog")).not_to_be_visible()
    print(f"PASS {width}px IRQ: 13 intervals with flags, both directions and both functions, 4 sources, raw evidence",flush=True)


def damaged(browser,base,irq,files,errors):
    page = browser.new_page(viewport={"width":320,"height":850})
    page.on("pageerror",lambda e:errors.append(str(e)))
    replacements = {}
    def corrupt(route):
        if route.request.url in replacements:
            route.fulfill(json={"text":replacements[route.request.url]})
        else:
            route.continue_()
    page.route("**/api/text/**",corrupt)
    for key,needle in (("key","31ps"),("sourceKey","> timestamp_tolerance"),
                       ("packageKey","timeunit 1ps"),("monitorKey","= $time;"),
                       ("logKey","actual_ps=12000001"),("faultLogKey","mismatches=2")):
        text = files[irq[key]].read_text(encoding="utf8")
        assert needle in text
        replacements.clear()
        replacements[base+"/api/text/"+irq[key]] = text.replace(needle,needle+"1",1)
        navigate(page,base,ROUTE)
        expect(page.locator("#irqLab")).to_have_attribute("data-state","error")
        expect(page.locator("#irqLab [role=alert]")).to_be_visible()
        assert not page.locator("#irqCase,#irqRaw,#irqLab button").count()
        fit(page)
    replacements.clear()
    navigate(page,base,ROUTE)
    expect(page.locator("#irqLab")).to_have_attribute("data-state","ready")
    page.close()
    print("PASS IRQ: 6 corrupted resources rejected, recovery verified",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path,help="Optional screenshot directory")
    args = parser.parse_args()
    db, files = server.library()
    irq = db["irq"]
    logs = [files[irq[k]].read_text(encoding="utf8") for k in ("logKey","faultLogKey")]
    assert irq["logDigests"]==[hashlib.sha256(t.encode()).hexdigest() for t in logs]
    logs = [t.splitlines() for t in logs]
    errors, blocked = [], []
    class ReadOnly(server.App):
        def do_POST(self):
            blocked.append(self.path)
            self.reply({"error":"Read only"},405)

        def log_message(self, fmt, *items):
            if len(items)>1 and str(items[1]).startswith(("4","5")):
                super().log_message(fmt,*items)
    with tempfile.TemporaryDirectory(prefix="ic-irq-ui-") as temp, server.make_server(0,Path(temp)) as srv:
        srv.RequestHandlerClass = ReadOnly
        base = f"http://127.0.0.1:{srv.server_port}"
        worker = threading.Thread(target=srv.serve_forever,daemon=True)
        worker.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                for width in (320,390,1440):
                    page = browser.new_page(viewport={"width":width,"height":900})
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.set_default_timeout(12000)
                    if width == 390:
                        navigate(page,base,"home")
                        page.get_by_role("button", name="深色模式").click()
                    verify_page(page,base,irq,files,logs,width,args.shots)
                    page.close()
                damaged(browser,base,irq,files,errors)
                assert not blocked and not errors and not srv.batches.history(), (blocked,errors)
                browser.close()
        finally:
            srv.shutdown()
            worker.join(5)
    print("PASS SPI IRQ job review UI and no simulation requests",flush=True)


if __name__ == "__main__":
    main()
