"""Cross-domain barrier exercises: disposable read-only course server and private Chrome."""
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

# Hand-derived from the launch clocks. Tuples are (logged source, logged destination or
# cancellation, observed release of busy, faulty return). The gate never drives hardware.
CASES = {
    "bar-count": dict(turns=[(16,45,100,22)],diff=22,effect=45,ask=22,answer=1,
                      method="task second_observer"),
    "bar-reuse": dict(turns=[(16,45,100,45),(106,135,190,106)],diff=106,effect=135,
                      ask=135,answer=0,method="function void setup_gate"),
    "bar-reset": dict(turns=[(16,25,None,25),(40,65,118,65)],diff=25,effect=65,
                      ask=25,answer=2,method="task cancel_transfer"),
}


def stamps(name):
    return [0]+[ns for start,stop,idle,_ in CASES[name]["turns"]
                for ns in (start,start+6,stop,idle) if ns]


def replay(case, files):
    name = case["id"]
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey","faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(log.encode()).hexdigest() for log in logs]
    for k, path in (("fixtureKey","src/fixture.sv"), ("key",case["file"])):
        source = files[case[k]].read_text(encoding="utf8")
        assert ("class bar_test" if k=="fixtureKey" else CASES[name]["method"]) in source
        sha = hashlib.sha256(source.encode()).hexdigest()
        assert all(f"SOURCE {path} SHA256 {sha}" in log for log in logs)
    for fault, log in enumerate(logs):
        turns = CASES[name]["turns"]
        assert log.count("UVM_ERROR fixture.sv(") == fault
        assert log.count("[BAR_CHECK] invalid rendezvous for "+name) == fault
        assert case["faultResult" if fault else "result"] in log
        header = f"BAR_BEGIN ns=0 case={name} fault={fault} threshold=2 auto={int(not(fault and name=='bar-reuse'))}"
        assert log.count(header) == 1
        observed = [int(t) for t in re.findall(r"^BAR_\w+ ns=(\d+) ",log,re.M)]
        assert list(dict.fromkeys(observed)) == stamps(name)
        for i,(start,stop,idle,bad) in enumerate(turns,1):
            word = "a1" if i==1 else "b2"
            epoch = int(name=="bar-reset" and i>1)
            ret = bad if fault else stop
            assert f"BAR_SRC ns={start} round={i} epoch={epoch} data={word} busy=1" in log
            if idle:
                assert f"BAR_DST ns={stop} round={i} epoch={epoch} data={word} busy=1" in log
                assert f"BAR_IDLE ns={idle} round={i} busy=0 received=0 waiters=0" in log
            else:
                assert f"BAR_DROP ns={stop} round={i} epoch=1 waiters=1" in log
                assert f"BAR_DST ns={stop} " not in log
            assert (f"BAR_RETURN ns={ret} round={i} epoch={epoch+int(not idle)} start_epoch={epoch} "
                    f"seen={int(ret==stop and bool(idle))} commit={int(bool(idle) or fault)}\n") in log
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
    assert page.locator("#barrierLab").evaluate("n=>n.scrollWidth<=n.clientWidth+1")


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
    page.locator(f'#main[data-route="practice/{name}"] #barrierLab[data-state=ready][data-ns="0"]').wait_for()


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


def verify_frame(page, name, raw, ns):
    q = page.locator
    expect(q("#barrierLab")).to_have_attribute("data-ns",str(ns))
    expect(q("[data-bar-step][aria-pressed=true]")).to_have_attribute("data-bar-step",str(ns))
    times = stamps(name)
    assert q("#barPrev").is_disabled() == (ns==0) and q("#barNext").is_disabled() == (ns==times[-1])
    rendered, events = [], []
    for label, log in zip(("正常组","故障组"),raw):
        entries = [(i,s) for i,s in enumerate(log,1) if
                   re.match(rf"^BAR_\w+ ns={ns} ",s) or ns==times[-1] and s.startswith("RESULT ")]
        assert entries
        rendered.append(label+"\n"+"\n".join(f"L{i}  {s}" for i,s in entries))
        events.append([s for _,s in entries])
    assert q("#barRaw").text_content() == "\n\n".join(rendered)
    titles = dict(BEGIN="建立屏障",SRC="源端登记",WAIT="查看等待数",RETURN="源侧等待返回",
                  DST="目的端登记",DROP="复位取消",IDLE="源端空闲")
    rows = []
    for fault, group in enumerate(events):
        labels = [titles[line.split()[0][4:]] for line in group if line.startswith("BAR_")]
        waiters = re.search(r" waiters=(\d+)", "\n".join(group))
        active = [row for row in CASES[name]["turns"] if row[0]<=ns]
        delivered = sum(1 for _,dest,idle,_ in active if idle and dest<=ns)
        done = sum(1 for _,dest,idle,bad in active if bad<=ns) if fault else delivered
        source = dest = "—"
        returned = received = allowed = "—"
        if active:
            _, stop, idle, bad = active[-1]
            source = ["A1","B2"][len(active)-1]
            if ns>=stop:
                dest = source if idle else "已取消"
            time = bad if fault else stop
            if ns>=time:
                returned = f"{time} ns"
                received = "是" if time>=stop and idle else "否"
                allowed = "是" if idle or fault else "否"
            else:
                returned = "还在等"
        rows.append([" · ".join(labels),"关" if name=="bar-reuse" and fault else "开",
                     waiters[1] if waiters else "—",returned,received,allowed,str(delivered),str(done)])
    columns = ["本时刻记录","自动复位","等待数快照","本轮等待返回","返回时已收到","本轮宣布完成",
               "累计实际交付","累计宣布完成"]
    expected = [[label,a,b,a!=b] for label,a,b in zip(columns,*rows)]
    actual = q("#barCompare .brTable>div:not(:first-child)").evaluate_all("""lines=>lines.map(row=>
         [...[...row.children].map(x=>x.textContent), row.classList.contains('brDiff')])""")
    assert actual==expected,(name,ns,actual,expected)
    assert q("#barCompare .brFlow b").all_text_contents()==[source,dest]
    expect(q("#barCompare .titleline")).to_contain_text(f"{ns} ns")
    assert q("#barWhy").inner_text().strip()
    fit(page)


def fixture(page, body, span):
    page.locator("#barFixture").click()
    expect(page.locator("#dialog")).to_contain_text("class bar_test")
    start,end = span
    target = page.locator("#dialog .lit")
    expect(target).to_have_count(end-start+1)
    assert target.all_text_contents() == [str(n)+body[n-1] for n in range(start,end+1)]
    page.keyboard.press("Escape")
    expect(page.locator("#dialog")).not_to_be_visible()


def verify_page(page, base, case, files, logs, lesson, width, shots):
    name = case["id"]
    plan = CASES[name]
    times = stamps(name)
    q = page.locator
    navigate(page,base,"practice/"+name)
    expect(q("#barrierLab")).to_have_attribute("data-state","ready")
    expect(q("#predictCode")).to_contain_text(plan["method"])
    assert not q("#prediction .feedback").count()
    assert q('#barrierLab a[href="#/project/cdcbus"]').count() == 1
    assert [int(s) for s in q("[data-bar-step]").all_text_contents()] == times
    assert "BAR_CHECK" not in q("#barrierLab").text_content()
    verify_frame(page,name,logs,0)
    source = files[case["fixtureKey"]].read_text(encoding="utf8").splitlines()
    fixture(page,source,(13,26))
    q("#barNext").click()
    verify_frame(page,name,logs,16)
    q("#barPrev").click()
    verify_frame(page,name,logs,0)
    q("#barDiff").click()
    verify_frame(page,name,logs,plan["diff"])
    fixture(page,source,(63,79))
    if shots:
        shots.mkdir(parents=True,exist_ok=True)
        q("#barrierLab").screenshot(path=str(shots/f"{name}-{width}.png"))
    q("#barEffect").click()
    verify_frame(page,name,logs,plan["effect"])
    fixture(page,source,(81,97))
    q("#barEvidence summary").click()
    expect(q("#barRaw")).to_be_visible()
    for ns in times:
        q(f'[data-bar-step="{ns}"]').click()
        verify_frame(page,name,logs,ns)
    expect(q("#barNext")).to_be_disabled()
    for value in ((plan["answer"]+1)%3,plan["answer"]):
        q(f'[data-bar-answer="{value}"]').click()
        right = value==plan["answer"]
        expect(q("#barFeedback")).to_have_attribute("data-ok",str(right).lower())
        expect(q("#barFeedback")).to_contain_text("判断正确" if right else "再看一次")
        verify_frame(page,name,logs,plan["ask"])
        assert not q("#prediction .feedback").count()
    prediction(page,case,logs)
    check_lesson(page,case,lesson,files)
    print(f"PASS {width}px {name}, {len(times)} times, commit {plan['diff']}, delivery {plan['effect']}, "
          "both logs, fixture, mini challenge, prediction and UVM source",flush=True)


def navigation(page, base, cases):
    navigate(page,base,"source")
    page.locator('[data-action="topic:2"]').click()
    rows = page.locator('.lessonrow[href*="uvm-bar-"]').evaluate_all("es=>es.map(e=>e.hash)")
    assert set(rows) == {"#/lesson/"+c["lesson"] for c in cases}
    navigate(page,base,"lesson/job-bar-review")
    links = page.locator('#main .article a[href*="practice/bar-"]').evaluate_all("es=>es.map(e=>e.hash)")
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
            needle = {"fixtureKey":"class bar_test","key":CASES[name]["method"]}.get(k,"BAR_SRC ns=16 ")
            assert needle in original
            replacements.clear()
            replacements[base+"/api/text/"+key] = original.replace(needle,needle+"0",1)
            navigate(page,base,"practice/"+name)
            expect(page.locator("#barrierLab")).to_have_attribute("data-state","error")
            expect(page.locator("#barrierLab [role=alert]")).to_be_visible()
            assert not page.locator("#barrierLab button,#barCompare,#barRaw").count()
            fit(page)
            count += 1
    replacements.clear()
    navigate(page,base,"practice/"+cases[0]["id"])
    expect(page.locator("#barrierLab")).to_have_attribute("data-state","ready")
    page.close()
    print(f"PASS {count} independent fixture, source, normal and fault evidence corruptions and recovery",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path,help="Optional screenshot directory")
    args = parser.parse_args()
    db, files = server.library()
    cases = [row for row in db["exercises"] if row["runner"] == "barrierlab"]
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
    with tempfile.TemporaryDirectory(prefix="ic-barrier-ui-") as temp, server.make_server(0,Path(temp)) as srv:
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
    print("PASS cross-domain barrier UI, source topic, job review and no simulation requests",flush=True)


if __name__ == "__main__":
    main()
