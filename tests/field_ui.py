"""UVM field macro exercises: disposable read-only course server and private Chrome."""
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

# Metrics in this order: automated comparison, printed text and bitstream.
CASES = {
    "fld-compare": dict(diff=3,ask=3,answer=1,metric=0,method="class compare_item"),
    "fld-print": dict(diff=3,ask=3,answer=2,metric=1,method="class print_item"),
    "fld-pack": dict(diff=2,ask=1,answer=0,metric=2,method="class pack_item"),
}
LABELS = ["原样","改标记","改地址","改数据","改方向"]
INPUTS = [(1,2,0xA5,0x11), (1,2,0xA5,0x22), (1,5,0xA5,0x11),
          (1,2,0x5A,0x11), (0,2,0xA5,0x11)]


def projection(name,n,fault):
    wr, addr, val, stamp = INPUTS[n-1]
    stream = f"{(wr<<11)|(addr<<8)|val:012b}" + (f"{stamp:08b}" if fault and name=="fld-pack" else "")
    printed = f"tx: {{ write: 'h{wr}  "
    if not fault or name!="fld-print":
        printed += f"address: 'h{addr}  "
    printed += f"value: 'h{val:x}  }}"
    wanted = int(n<=2)
    cols = [wanted]*3
    bad = int(fault and n==CASES[name]["diff"])
    cols[CASES[name]["metric"]] ^= bad
    return stream,printed,wanted,cols,bad


def replay(case, files):
    name = case["id"]
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey","faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(log.encode()).hexdigest() for log in logs]
    for k, path in (("fixtureKey","src/fixture.sv"), ("key",case["file"])):
        source = files[case[k]].read_text(encoding="utf8")
        assert ("class field_test" if k=="fixtureKey" else CASES[name]["method"]) in source
        sha = hashlib.sha256(source.encode()).hexdigest()
        assert all(f"SOURCE {path} SHA256 {sha}" in log for log in logs)
    for fault, log in enumerate(logs):
        assert log.count(f"FLD_BEGIN ns=0 case={name} fault={fault}") == 1
        assert "FLD_LEGACY ns=0 source=5a copied=5a equal=1 bits=8" in log
        assert len(re.findall("^FLD_",log,re.M))==24
        for n in range(1,6):
            stream,printed,want,cols,bad = projection(name,n,fault)
            assert f"FLD_PRINT ns={n} n={n} text={printed}\n" in log
            assert (f"FLD_VIEW ns={n} n={n} equal={cols[0]} text_equal={cols[1]} packed_equal={cols[2]} "
                    f"bits={len(stream)} stream={stream}\n") in log
            assert f"FLD_CHECK ns={n} n={n} want={want} got={want^bad} bad={bad}\n" in log
    return [l.splitlines() for l in logs]


def navigate(page, base, route):
    url = base + "/#/" + route
    if url == page.url:
        page.reload()
    else:
        page.goto(url)
    page.locator(f'#main[data-route="{route}"]').wait_for()


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (page.url,page.viewport_size)
    assert page.locator("#fieldLab").evaluate("n=>n.scrollWidth<=n.clientWidth+1")


def check_lesson(page, case, source, files):
    name = case["id"]
    page.locator(f'#main .article a[href="#/lesson/{case["lesson"]}"]').first.click()
    lines = files[source["key"]].read_text(encoding="utf8").splitlines()
    start,end = source["line"],source["end"]
    entries = page.locator("#sourceCode .lit")
    expect(entries).to_have_count(end-start+1)
    assert entries.all_text_contents() == [str(i)+lines[i-1] for i in range(start,end+1)]
    expect(page.locator(f'#main .article a[href="{source["url"]}"]')).to_have_count(1)
    page.locator(f'#main .article a[href="#/practice/{name}"]').first.click()
    page.locator(f'#main[data-route="practice/{name}"] #fieldLab[data-state=ready][data-step="1"]').wait_for()


def prediction(page, case, logs):
    name = case["id"]
    for value, flag in (((case["answer"]+1)%3,"bad"),(case["answer"],"right")):
        page.locator(f'[data-action="predict:{value}"]').click()
        expect(page.locator(f"#prediction .feedback.{flag}")).to_be_visible()
    for result in ("result","faultResult"):
        expect(page.locator("#prediction .feedback pre")).to_contain_text(case[result])
    for index,action in enumerate(("svLog","svFaultLog")):
        page.locator(f'[data-action="{action}:{name}"]').click()
        expect(page.locator("#dialog pre.log")).to_be_visible()
        assert page.locator("#dialog pre.log").text_content().splitlines() == logs[index]
        page.keyboard.press("Escape")
    fit(page)


def verify_frame(page, name, raw, n):
    q = page.locator
    expect(q("#fieldLab")).to_have_attribute("data-step",str(n))
    expect(q("[data-fld-step][aria-pressed=true]")).to_have_attribute("data-fld-step",str(n))
    assert q("#fldPrev").is_disabled()==(n==1) and q("#fldNext").is_disabled()==(n==5)
    rendered, rows, samples = [], [], []
    for fault, log in enumerate(raw):
        entries = [(i,s) for i,s in enumerate(log,1) if
                   re.match(rf"^FLD_\w+ ns=(0|{n}) ",s) or n==5 and s.startswith("RESULT ")]
        assert len(entries)==8+(n==5)
        rendered.append(("故障组" if fault else "正常组")+"\n"+"\n".join(f"L{i}  {s}" for i,s in entries))
        stream,printed,want,cols,bad = projection(name,n,fault)
        samples += [printed,stream]
        decision = ("误报不同" if want else "漏判不同") if bad else "符合规则"
        rows.append([*["相同" if bit else "不同" for bit in [want,*cols]],f"{len(stream)} 位",decision])
    assert q("#fldRaw").text_content() == "\n\n".join(rendered)
    columns = ["规则要求","compare()","打印文本","打包位串","位宽","本题判定"]
    expected = [[label,a,b,a!=b] for label,a,b in zip(columns,*rows)]
    actual = q("#fldCompare .fldTable>div:not(:first-child)").evaluate_all("""lines=>lines.map(row=>
         [...[...row.children].map(x=>x.textContent), row.classList.contains('fldDiff')])""")
    assert actual==expected,(name,n,actual,expected)
    expected = [f"{a:X} → {b:X}" for a,b in zip(INPUTS[0],INPUTS[n-1])]
    assert q("#fldCompare .fldFlow b").all_text_contents()==expected
    assert q("#fldCompare .fldFlow .fldEdit").count()==int(n!=1)
    assert q("#fldCompare .fldSamples code").all_text_contents()==samples
    expect(q("#fldCompare .titleline")).to_contain_text(f"第 {n} 组")
    assert q("#fldWhy").inner_text().strip()
    fit(page)


def fixture(page, body, span, selector="#fldFixture"):
    page.locator(selector).click()
    expect(page.locator("#dialog")).to_contain_text("class field_test")
    start,end = span
    target = page.locator("#dialog .lit")
    expect(target).to_have_count(end-start+1)
    assert target.all_text_contents() == [str(n)+body[n-1] for n in range(start,end+1)]
    page.keyboard.press("Escape")
    expect(page.locator("#dialog")).not_to_be_visible()


def verify_page(page, base, case, files, logs, lesson, width, shots):
    name = case["id"]
    plan = CASES[name]
    q = page.locator
    navigate(page,base,"practice/"+name)
    expect(q("#fieldLab")).to_have_attribute("data-state","ready")
    expect(q("#predictCode")).to_contain_text(plan["method"])
    assert not q("#prediction .feedback").count()
    assert q('#fieldLab a[href="#/project/uvm-spi"]').count() == 1
    assert q("[data-fld-step]").all_text_contents()==[f"{i} · {label}" for i,label in enumerate(LABELS,1)]
    verify_frame(page,name,logs,1)
    source = files[case["fixtureKey"]].read_text(encoding="utf8").splitlines()
    fixture(page,source,(19,29))
    q("#fldNext").click()
    verify_frame(page,name,logs,2)
    q("#fldPrev").click()
    verify_frame(page,name,logs,1)
    q("#fldDiff").click()
    verify_frame(page,name,logs,plan["diff"])
    fixture(page,source,(120,138))
    if shots:
        shots.mkdir(parents=True,exist_ok=True)
        q("#fieldLab").screenshot(path=str(shots/f"{name}-{width}.png"))
    q("#fldProbe summary").click()
    fixture(page,source,(69,82),"#fldLegacy")
    q("#fldEvidence summary").click()
    expect(q("#fldRaw")).to_be_visible()
    for n in range(1,6):
        q(f'[data-fld-step="{n}"]').click()
        verify_frame(page,name,logs,n)
    expect(q("#fldNext")).to_be_disabled()
    for value in ((plan["answer"]+1)%3,plan["answer"]):
        q(f'[data-fld-answer="{value}"]').click()
        right = value==plan["answer"]
        expect(q("#fldFeedback")).to_have_attribute("data-ok",str(right).lower())
        expect(q("#fldFeedback")).to_contain_text("判断正确" if right else "再看一次")
        verify_frame(page,name,logs,plan["ask"])
        assert not q("#prediction .feedback").count()
    prediction(page,case,logs)
    check_lesson(page,case,lesson,files)
    print(f"PASS {width}px {name}, 5 inputs, first disagreement {plan['diff']}, "
          "both logs, field edits, probe, prediction and source",flush=True)


def navigation(page, base, cases):
    navigate(page,base,"source")
    page.locator('[data-action="topic:3"]').click()
    rows = page.locator('.lessonrow[href*="uvm-field-"]').evaluate_all("es=>es.map(e=>e.hash)")
    assert set(rows) == {"#/lesson/"+c["lesson"] for c in cases}
    navigate(page,base,"lesson/job-field-review")
    links = page.locator('#main .article a[href*="practice/fld-"]').evaluate_all("es=>es.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+name for name in CASES}


def damaged(browser, base, cases, files, errors):
    page = browser.new_page(viewport={"width":320, "height":850})
    page.on("pageerror",lambda e:errors.append(str(e)))
    replacements = {}
    def corrupt(route):
        if route.request.url in replacements:
            route.fulfill(json={"text":replacements[route.request.url]})
        else:
            route.continue_()
    page.route("**/api/text/**",corrupt)
    count = 0
    for case in cases:
        name = case["id"]
        fields = ("logKey","faultLogKey","fixtureKey","key")
        for k in fields:
            key = case[k]
            original = files[key].read_text(encoding="utf8")
            needle = {"fixtureKey":"class field_test","key":CASES[name]["method"]}.get(k,"FLD_VIEW ns=3 ")
            assert needle in original
            replacements.clear()
            replacements[base+"/api/text/"+key] = original.replace(needle,needle+"0",1)
            navigate(page,base,"practice/"+name)
            expect(page.locator("#fieldLab")).to_have_attribute("data-state","error")
            expect(page.locator("#fieldLab [role=alert]")).to_be_visible()
            assert not page.locator("#fieldLab button,#fldCompare,#fldRaw").count()
            fit(page)
            count += 1
    replacements.clear()
    navigate(page,base,"practice/"+cases[0]["id"])
    expect(page.locator("#fieldLab")).to_have_attribute("data-state","ready")
    page.close()
    print(f"PASS {count} independent fixture, source, normal and fault evidence corruptions and recovery",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path,help="Optional screenshot directory")
    args = parser.parse_args()
    db, files = server.library()
    cases = [row for row in db["exercises"] if row["runner"] == "fieldlab"]
    lessons = {row["id"]:row for row in db["source"]}
    assert len(cases)==3 and {c["id"] for c in cases}==set(CASES)
    logs = {c["id"]:replay(c,files) for c in cases}
    errors, blocked = [], []
    class ReadOnly(server.App):
        def do_POST(self):
            blocked.append(self.path)
            self.reply({"error":"Read only"},405)

        def log_message(self, fmt, *items):
            if len(items)>1 and str(items[1]).startswith(("4","5")):
                super().log_message(fmt,*items)
    with tempfile.TemporaryDirectory(prefix="ic-field-ui-") as temp, server.make_server(0,Path(temp)) as srv:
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
                    for case in cases:
                        verify_page(page,base,case,files,logs[case["id"]],lessons[case["lesson"]],width,args.shots)
                    navigation(page,base,cases)
                    page.close()
                damaged(browser,base,cases,files,errors)
                assert not blocked and not errors and not srv.batches.history(), (blocked,errors)
                browser.close()
        finally:
            srv.shutdown()
            worker.join(5)
    print("PASS UVM field operations UI, source topic, job review and no simulation requests",flush=True)


if __name__ == "__main__":
    main()
