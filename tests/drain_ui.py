"""Real HTTP and Chrome regression for all three drain exercises.

Run with python tests/drain_ui.py. The test reads the real course and log files,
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

# Each tuple is an independent schedule. The first two positions are setup.
CASES = {
    "drn-path": dict(times=[-2,-1,0,4,10,12], first=-1, end=[12,4], sends=[0],
                     checked=[[10],[]], waits=[["4–12"],[]]),
    "drn-overlap": dict(times=[-2,-1,0,1,4,7,9,11,12,14,16], first=-1, end=[16,12], sends=[0,1],
                        checked=[[9,14],[9]], waits=[["4–12","7–11","12–16"],["4–12","7–11"]]),
    "drn-rearm": dict(times=[-2,-1,0,4,6,9,10,12,17,18], first=9, end=[18,12], sends=[0,9],
                      checked=[[6,17],[6]], waits=[["4–9","10–18"],["4–12"]]),
}
KEYS = set(CASES)


def raw_events(rows):
    return [s for s in rows if s.startswith(("DRN_", "RESULT ", "UVM_ERROR fixture.sv"))
            or ("[TEST_DONE]" in s and s.startswith("UVM_INFO"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#drainLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#drainLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text("task check_"+name[4:])
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#drnPrev")).to_be_disabled()
    plan = CASES[name]
    times = plan["times"]
    expect(q("[data-drn-step]")).to_have_count(len(times))
    expect(q(".drnLane i")).to_have_count(0)
    expect(q(".drnCount strong")).to_have_text(["0"]*6)
    expect(q("#drainLab")).not_to_contain_text("DRAIN_CHECK")
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    for key, path in (("fixtureKey", "src/fixture.sv"), ("key", case["file"])):
        digest = hashlib.sha256(files[case[key]].read_bytes()).hexdigest()
        assert all("SOURCE "+path+" SHA256 "+digest in s for s in logs)
    q("#drnNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#drnPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    for button, flag, t in [("Diff", "change", plan["first"]), ("Drop", "drop", 4),
                            ("Result", "report", times[-1]), ("Fault", "fault", plan["end"][1])]:
        q("#drn"+button).click()
        expect(host).to_have_attribute("data-"+flag, "true")
        expect(host).to_have_attribute("data-step", str(times.index(t)))
        expect(host).to_have_attribute("data-time", str(t))
    q("#drnFixture").click()
    expect(q("#dialog")).to_contain_text("class drain_test")
    expect(q("#dialog .lit").first).to_contain_text("103")
    expect(q("#dialog .lit").filter(has_text="DRAIN_CHECK")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#drnRaw summary").click()
    seen = [[], []]
    for i,t in enumerate(times):
        q(f'[data-drn-step="{i}"]').click()
        assert host.get_attribute("data-step") == str(i)
        assert host.get_attribute("data-time") == str(t)
        assert q("#drnNote").inner_text().strip()
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#drnRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                seen[j].append(text)
            box = q(".drnBox").nth(j)
            end = plan["end"][j]
            assert box.get_attribute("data-end") == (str(end) if t >= end else "")
            sent = sum(x <= t for x in plan["sends"])
            compared = sum(x <= t for x in plan["checked"][j])
            assert box.locator(".drnCount strong").all_text_contents() == list(map(str,(sent,compared,sent-compared)))
            if t == end and j:
                expect(box).to_contain_text("DRAIN_CHECK")
            if t > end:
                expect(box).to_contain_text("已在 "+str(end)+" ns 结束")
                expect(q("#drnRaw>div>div").nth(j).locator("code")).to_have_count(0)
            if name == "drn-rearm":
                expect(box.locator('i[data-cancel=true]')).to_have_count(int(not j and t>=9))
            if t == times[-1]:
                bars = box.locator(".drnLane i").evaluate_all("items=>items.map(x=>x.title.split(' ')[0])")
                assert bars == plan["waits"][j], (name,j,bars)
    expect(q("#drnNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    q("#drnPrev").click()
    expect(host).to_have_attribute("data-step", str(len(times)-2))
    q("#drnResult").click()
    expect(q(".drnBox").first).not_to_contain_text("DRAIN_CHECK")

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
    q(f'#main[data-route="practice/{name}"] #drainLab[data-state=ready]').wait_for()
    expect(q("#drainLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, timeline, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:5"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-drain-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-drain-review")
    links = page.locator('#main .article a[href*="#/practice/drn-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = {"fixtureKey": "class drain_test", "key": "task check_"}.get(field, "DRN_EDGE ns=4 op=drop")
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#drainLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#drainLab [role=alert]")).to_be_visible()
    expect(page.locator(".drnBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "drainlab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register drainlab and all three exercises first"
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
