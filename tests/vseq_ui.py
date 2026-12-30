"""Dual-sequencer exercises: disposable read-only course server and private Chrome."""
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

# Derived from the two clocks, the original unmodified drivers and the finite
# child schedules. Check measured event values separately from their UI labels.
CASES = {
    "vsq-ready":dict(times=[31,45,46,55,72,88,89,104,105,136,152,153,250],
                     diff=89,ask=88,answer=1,method="class ready_plan",rule="首次读成交"),
    "vsq-join":dict(times=[31,45,55,104,105,136,137,152,250],
                    diff=45,ask=137,answer=2,method="class join_plan",rule="两条均结束"),
    "vsq-stop":dict(times=[31,45,55,62,63,104,105,136,152,250],
                    diff=63,ask=152,answer=0,method="class stop_plan",rule="原读者完成"),
}
TITLES = dict(BEGIN="协调启动",CHILD="读者启动",ISSUE="发起读",DONE="驱动完成通知",
              WRITE="写成交",READ="读沿",VISIBLE="采到非空",KILL="取消",
              RULE="判定",RECOVER="补救",RETURN="父序列返回",SUMMARY="收尾")


def replay(case, files):
    name = case["id"]
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey","faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(log.encode()).hexdigest() for log in logs]
    for k, path in (("fixtureKey","src/fixture.sv"), ("key",case["file"])):
        source = files[case[k]].read_text(encoding="utf8")
        assert ("class virtual_test" if k=="fixtureKey" else CASES[name]["method"]) in source
        sha = hashlib.sha256(source.encode()).hexdigest()
        assert all(f"SOURCE {path} SHA256 {sha}" in log for log in logs)
    for fault, log in enumerate(logs):
        assert f"VSQ_BEGIN ns=31 case={name} fault={fault}\n" in log
        assert "VSQ_WRITE ns=55 data=a1 full=0\n" in log
        assert "VSQ_VISIBLE ns=104 empty=0\n" in log
        assert "VSQ_READ ns=152 empty=0 accepted=1 data=a1\n" in log
        assert log.count("VSQ_READ ns=88 empty=1 accepted=0 data=--") == int(fault and name=="vsq-ready")
        assert log.count("VSQ_KILL ns=62") == int(name=="vsq-stop")
        assert log.count("[SB] matches=1 mismatches=0 peak_occupancy(model)=1")==1
    times = {int(n) for log in logs for n in re.findall(r"^VSQ_\w+ ns=(\d+) ",log,re.M)}
    assert sorted(times|{250})==CASES[name]["times"]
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
    assert page.locator("#vseqLab").evaluate("n=>n.scrollWidth<=n.clientWidth+1")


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
    page.locator(f'#main[data-route="practice/{name}"] #vseqLab[data-state=ready][data-ns="31"]').wait_for()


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


def state(name,ns,fault):
    ready = name=="vsq-ready"
    stop = name=="vsq-stop"
    early = ready and fault
    decision = CASES[name]["diff"] if fault else {"vsq-ready":153,"vsq-join":136,"vsq-stop":63}[name]
    rule = "未判定" if ns<decision else f"{decision} ns · "+("错误" if fault else "符合")
    answer = "—" if ns<decision else (
        ("1 / 0" if ready else "0 / 1") if fault else ("0 / 0" if stop else "1 / 1"))
    writer = "执行中" if ns<45 else "45 ns 返回"
    def read(issued,done):
        return "等待非空" if ns<issued else "已发起读" if ns<done else f"{done} ns 返回"
    if stop:
        initial = "授权前暂停" if ns<62 else "已调用 kill" if ns==62 else "已停止"
    elif ready and ns<46:
        initial = "未启动"
    else:
        initial = read(46,72) if early else read(105,136)
    recovery = read(105,136) if (stop and ns>=63 or early and ns>=89) else "未启动"
    end = 153 if ready and not fault else 137 if name=="vsq-join" else 136
    return [writer,initial,recovery,f"{end} ns 返回" if ns>=end else "协调中",
            str(int(early and ns>=88)),"152 ns · A1" if ns>=152 else "未读走",answer,rule]


def verify_frame(page,name,raw,ns):
    q = page.locator
    expect(q("#vseqLab")).to_have_attribute("data-ns",str(ns))
    expect(q("[data-vsq-step][aria-pressed=true]")).to_have_attribute("data-vsq-step",str(ns))
    assert q("#vsqPrev").is_disabled()==(ns==31) and q("#vsqNext").is_disabled()==(ns==250)
    rendered, tables = [], []
    for fault, log in enumerate(raw):
        entries = [(i,s) for i,s in enumerate(log,1) if re.match(rf"^VSQ_\w+ ns={ns}(?: |$)",s) or
                   ns==250 and (s.startswith("RESULT ") or s.startswith("UVM_ERROR fixture.sv") or
                   s.startswith("UVM_INFO tb/uvm/"))]
        heading = "故障组" if fault else "正常组"
        rendered.append(heading+"\n"+("\n".join(f"L{i}  {s}" for i,s in entries) or "本时刻无新增记录"))
        labels = ("收尾" if ns==250 else " · ".join(TITLES[s.split()[0][4:]] for _,s in entries)) or "—"
        tables.append([labels,*state(name,ns,fault)])
    assert q("#vsqRaw").text_content()=="\n\n".join(rendered),(name,ns,q("#vsqRaw").text_content(),rendered)
    headers = ["本时刻记录","写者","原读者","恢复读者","父序列","累计空读","有效读回",CASES[name]["rule"],"规则核验"]
    expected = [[label,a,b,a!=b] for label,a,b in zip(headers,*tables)]
    actual = q("#vsqCompare .vqTable>div:not(:first-child)").evaluate_all("""lines=>lines.map(row=>
         [...[...row.children].map(x=>x.textContent), row.classList.contains('vqDiff')])""")
    assert actual==expected,(name,ns,actual,expected)
    assert q("#vsqCompare .vqFlow b").all_text_contents()==[
        "已接收 A1" if ns>=55 else "未接收","曾采到非空" if ns>=104 else "未见非空"]
    expect(q("#vsqCompare .titleline")).to_contain_text(f"{ns} ns")
    assert q("#vsqWhy").inner_text().strip()
    fit(page)


def fixture(page, body, span):
    page.locator("#vsqFixture").click()
    expect(page.locator("#dialog")).to_contain_text("class virtual_test")
    start,end = span
    target = page.locator("#dialog .lit")
    expect(target).to_have_count(end-start+1)
    assert target.all_text_contents() == [str(n)+body[n-1] for n in range(start,end+1)]
    page.keyboard.press("Escape")
    expect(page.locator("#dialog")).not_to_be_visible()


def verify_page(page, base, case, files, logs, lesson, width, shots):
    name = case["id"]
    plan = CASES[name]
    times = plan["times"]
    q = page.locator
    navigate(page,base,"practice/"+name)
    expect(q("#vseqLab")).to_have_attribute("data-state","ready")
    expect(q("#predictCode")).to_contain_text(plan["method"])
    assert not q("#prediction .feedback").count()
    assert q('#vseqLab a[href="#/project/uvm-async"]').count() == 1
    assert [int(s) for s in q("[data-vsq-step]").all_text_contents()] == times
    verify_frame(page,name,logs,31)
    source = files[case["fixtureKey"]].read_text(encoding="utf8").splitlines()
    fixture(page,source,(127,138))
    q("#vsqNext").click()
    verify_frame(page,name,logs,45)
    q("#vsqPrev").click()
    verify_frame(page,name,logs,31)
    q("#vsqDiff").click()
    verify_frame(page,name,logs,plan["diff"])
    fixture(page,source,(79,101))
    if shots:
        shots.mkdir(parents=True,exist_ok=True)
        q("#vseqLab").screenshot(path=str(shots/f"{name}-{width}.png"))
    q("#vsqRead").click()
    verify_frame(page,name,logs,152)
    fixture(page,source,(20,41))
    q("#vsqEvidence summary").click()
    expect(q("#vsqRaw")).to_be_visible()
    for ns in times:
        q(f'[data-vsq-step="{ns}"]').click()
        verify_frame(page,name,logs,ns)
    expect(q("#vsqNext")).to_be_disabled()
    for value in ((plan["answer"]+1)%3,plan["answer"]):
        q(f'[data-vsq-answer="{value}"]').click()
        right = value==plan["answer"]
        expect(q("#vsqFeedback")).to_have_attribute("data-ok",str(right).lower())
        expect(q("#vsqFeedback")).to_contain_text("判断正确" if right else "再看一次")
        verify_frame(page,name,logs,plan["ask"])
        assert not q("#prediction .feedback").count()
    prediction(page,case,logs)
    check_lesson(page,case,lesson,files)
    print(f"PASS {width}px {name}, {len(times)} times, decision {plan['diff']}, read 152, "
          "both logs, fixture, mini challenge, prediction and UVM source",flush=True)


def navigation(page, base, cases):
    navigate(page,base,"source")
    page.locator('[data-action="topic:2"]').click()
    rows = page.locator('.lessonrow[href*="uvm-vseq-"]').evaluate_all("es=>es.map(e=>e.hash)")
    assert set(rows) == {"#/lesson/"+c["lesson"] for c in cases}
    navigate(page,base,"lesson/job-vseq-review")
    links = page.locator('#main .article a[href*="practice/vsq-"]').evaluate_all("es=>es.map(e=>e.hash)")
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
            needle = {"fixtureKey":"class virtual_test","key":CASES[name]["method"]}.get(k,"VSQ_WRITE ns=55 ")
            assert needle in original
            replacements.clear()
            replacements[base+"/api/text/"+key] = original.replace(needle,needle+"0",1)
            navigate(page,base,"practice/"+name)
            expect(page.locator("#vseqLab")).to_have_attribute("data-state","error")
            expect(page.locator("#vseqLab [role=alert]")).to_be_visible()
            assert not page.locator("#vseqLab button,#vsqCompare,#vsqRaw").count()
            fit(page)
            count += 1
    replacements.clear()
    navigate(page,base,"practice/"+cases[0]["id"])
    expect(page.locator("#vseqLab")).to_have_attribute("data-state","ready")
    page.close()
    print(f"PASS {count} independent fixture, source, normal and fault evidence corruptions and recovery",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path,help="Optional screenshot directory")
    args = parser.parse_args()
    db, files = server.library()
    cases = [row for row in db["exercises"] if row["runner"] == "vseqlab"]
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
    with tempfile.TemporaryDirectory(prefix="ic-vseq-ui-") as temp, server.make_server(0,Path(temp)) as srv:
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
    print("PASS dual-sequencer UI, source topic, job review and no simulation requests",flush=True)


if __name__ == "__main__":
    main()
