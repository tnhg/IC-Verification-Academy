"""Real HTTP and Chrome regression for all three sequencer lock exercises.

Run with python tests/lock_ui.py. The test reads the real course and log files,
uses an ephemeral local port and a temporary history, and never invokes XSim.
"""
from pathlib import Path
import hashlib
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT = next(path for path in Path(__file__).resolve().parents if (path/"server.py").is_file())
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import server

# Absolute times and actors are specified independently of the replay implementation.
CASES = {
    "lck-pair": dict(times=[6,8,10,15,16,17,18,20,25,26,27,30,35,36], diff=17,
                     pins=["A 写 A5","A 读 A5","B 写 3C"], other=["A 写 A5","B 写 3C","A 读 3C"],
                     grants=["A 读","B 写"], choices=[["B 写","B 写"],["A 读","A 读"],["B 写","B 写"],["空拍","空拍"]]),
    "lck-child": dict(times=[6,10,15,16,17,20,25,26,28,30,35,36],diff=17,
                      pins=["A 写 A5","C 读 A5","已结束"],other=["A 写 A5","无访问","C 读 A5"],
                      grants=["C 读","—"], choices=[["C 读","C 读"],["C 读","空拍"],["空拍","空拍"],["C 读","C 读"]]),
    "lck-grab": dict(times=[6,10,11,12,15,16,20,25,26,27,30,35,36],diff=12,
                     pins=["A 写 A5","C 读 A5","B 写 3C"], other=["A 写 A5","B 写 3C","C 读 3C"],
                     grants=["C 读","B 写"], choices=[["B 写","B 写"],["空拍","空拍"],["B 写","B 写"],["C 读","C 读"]]),
}
KEYS = set(CASES)

def raw_events(rows):
    return [s for s in rows if s.startswith(("LCK_", "RESULT ", "UVM_ERROR fixture.sv"))
            or ("[TEST_DONE]" in s and s.startswith("UVM_INFO"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#lockLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#lockLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text("extends access_seq")
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#lckPrev")).to_be_disabled()
    plan = CASES[name]
    times = ["0"] + [str(x) for x in plan["times"]] + ["Infinity"]
    count = len(times)
    expect(q("[data-lck-step]")).to_have_count(count)
    expect(q(".lckPins b")).to_have_text(["—"]*6)
    expect(host).not_to_contain_text("LOCK_CHECK")
    expect(q("[data-lck-owner]")).to_have_count(0)
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    for key, path in (("fixtureKey", "src/fixture.sv"), ("key", case["file"])):
        digest = hashlib.sha256(files[case[key]].read_bytes()).hexdigest()
        assert all("SOURCE "+path+" SHA256 "+digest in s for s in logs)
    q("#lckNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#lckPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    for button, flag, ns in [("Diff","change",plan["diff"]),("Grant","grant",20),
                             ("Read","read",25),("Result","report","Infinity")]:
        q("#lck"+button).click()
        expect(host).to_have_attribute("data-"+flag, "true")
        expect(host).to_have_attribute("data-at", str(ns))
    q("#lckFixture").click()
    expect(q("#dialog")).to_contain_text("class lock_test")
    expect(q("#dialog .lit").first).to_contain_text("157")
    expect(q("#dialog .lit").filter(has_text="LOCK_CHECK")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#lckRaw summary").click()
    q("#lckCalc summary").click()
    seen = [[], []]
    for i, t in enumerate(times):
        q(f'[data-lck-step="{i}"]').click()
        assert host.get_attribute("data-step") == str(i) and host.get_attribute("data-at") == t
        assert q("#lckNote").inner_text().strip()
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#lckRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                if t!="Infinity":
                    assert " ns="+t in text, (name, t, text)
                seen[j].append(text)
            box = q(".lckBox").nth(j)
            pins = plan["other" if j else "pins"]
            expected = [x if float(t) >= edge else "—" for x,edge in zip(pins,(15,25,35))]
            expect(box.locator(".lckPins b")).to_have_text(expected)
            expect(box).to_have_attribute("data-errors",str(int(j and float(t)>=36)))
            if t=="20":
                expect(box.locator(".lckState b").nth(1)).to_have_text(plan["grants"][j])
            if t=="12" and not j:
                expect(box.locator(".lckState b")).to_have_text(["C","A 写","00","—"])
            if name=="lck-child" and t=="20" and j:
                expect(box).to_contain_text("本次取件为空")
            if t=="36":
                expect(box).to_contain_text(("数据正确，超时" if name=="lck-child" else "数据不同且超时") if j else "按时读到 A5")
        if t=="20":
            before=q(".lckStreams").inner_text()
            for owner, labels in zip(("", "A", "B", "C"),plan["choices"]):
                control=q(f'[data-lck-owner="{owner}"]')
                control.click()
                expect(control).to_have_attribute("aria-pressed","true")
                expect(q("#lckAnswer strong")).to_have_text(labels)
                fit(page, name, owner)
            assert before==q(".lckStreams").inner_text() and host.get_attribute("data-step")==str(i)
    expect(q("#lckNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    expect(q(".lckBox").last).to_contain_text("LOCK_CHECK")
    expect(q(".lckBox").first).not_to_contain_text("LOCK_CHECK")
    q("#lckPrev").click()
    expect(host).to_have_attribute("data-step", str(count-2))
    q("#lckResult").click()

    q(f'[data-action="predict:{(case["answer"]+1)%3}"]').click()
    expect(q("#prediction .feedback.bad")).to_be_visible()
    q(f'[data-action="predict:{case["answer"]}"]').click()
    expect(q("#prediction .feedback.right")).to_be_visible()
    for result in ("result", "faultResult"):
        expect(q("#prediction .feedback pre")).to_contain_text(case[result])
    fit(page, name, "prediction")
    for j, action in enumerate(("svLog", "svFaultLog")):
        q(f'[data-action="{action}:{name}"]').click()
        expect(q("#dialog pre.log")).to_be_visible()
        assert q("#dialog pre.log").text_content().splitlines() == raw[j]
        page.keyboard.press("Escape")
    q(f'#main .article a[href="#/lesson/{chapter}"]').first.click()
    q(f'#main[data-route="lesson/{chapter}"]').wait_for()
    source = files[lesson["key"]].read_text(encoding="utf8").splitlines()
    a, b = lesson["line"], lesson["end"]
    expect(q("#sourceCode .lit")).to_have_count(b-a+1)
    assert q("#sourceCode .lit").all_text_contents() == [
        str(i)+source[i-1] for i in range(a, b+1)
    ], (chapter, "source or line numbers")
    expect(q(f'#main .article a[href="{lesson["url"]}"]')).to_have_count(1)
    q(f'#main .article a[href="#/practice/{name}"]').first.click()
    q(f'#main[data-route="practice/{name}"] #lockLab[data-state=ready]').wait_for()
    expect(q("#lockLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, timeline, 4 ownership trials, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:2"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-lock-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-lock-review")
    links = page.locator('#main .article a[href*="#/practice/lck-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = {"fixtureKey": "class lock_test", "key": "extends access_seq"}.get(field, "LCK_PIN ns=15")
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#lockLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#lockLab [role=alert]")).to_be_visible()
    expect(page.locator(".lckBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "locklab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register locklab and all three exercises first"
    with tempfile.TemporaryDirectory() as tmp:
        srv = server.make_server(0, Path(tmp))
        blocked = []

        def readonly(handler):
            blocked.append(handler.path)
            handler.reply({}, 403)

        # Private ephemeral server only. No simulator or batch can be launched by this test.
        srv.RequestHandlerClass = type("ReadOnly", (srv.RequestHandlerClass,), {"do_POST": readonly})
        base = f"http://127.0.0.1:{srv.server_port}/"
        worker = threading.Thread(target=srv.serve_forever, daemon=True)
        worker.start()
        errors = []
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                for width in (320, 390, 1360):
                    page = browser.new_page(viewport=dict(width=width, height=910))
                    page.set_default_timeout(7000)
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    for case in cases:
                        verify_case(page, base, width, case, files, source[case["lesson"]])
                    check_course_links(page, base, cases)
                    page.close()
                for key in ("logKey", "faultLogKey", "fixtureKey", "key"):
                    reject_damaged(browser, base, cases[0], key, errors)
                assert not errors and not blocked and srv.batches.history() == [], (errors, blocked)
                print("PASS source topic, job links and four independent evidence corruptions")
                browser.close()
        finally:
            srv.shutdown()
            srv.server_close()
            worker.join(timeout=5)


if __name__ == "__main__":
    main()
