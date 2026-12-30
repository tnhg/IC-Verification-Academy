"""Real HTTP and Chrome regression for all three byte exercises.

Run with python tests/byte_ui.py. The test reads the real course and log files,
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

# Per step expectations from independent register and interface requirements.
CASES = {
    "byt-mask": dict(steps=7, diff=3, pred=4, check=5,
                     accepted=[(2,0xA63C,0xC35A,2)],
                     samples=[(5,"C33C","A65A",1,1)]),
    "byt-field": dict(steps=15, diff=1, pred=4, check=5,
                      accepted=[(2,0xA63C,0xD452,1),(6,0xA652,0x7B89,2),(10,0x7B52,0x915E,3)],
                      samples=[(5,"A652","D452",1,1),(9,"7B52","D452",2,2),(13,"915E","915E",3,2)]),
    "byt-repeat": dict(steps=9, diff=5, pred=6, check=7,
                       accepted=[(2,0xA63C,0x1342,3)],
                       samples=[(7,"B542","A642",2,1)]),
}
KEYS = set(CASES)


def apply_lanes(old, data, mask, toggle):
    hi, lo = divmod(old, 256)
    x, y = divmod(data, 256)
    if mask & 2:
        hi = (hi ^ x) if toggle else x
    if mask & 1:
        lo = y
    return f"{hi:02X}{lo:02X}"


def raw_events(rows):
    return [s for s in rows if s.startswith(("BYT_", "RESULT ", "UVM_ERROR fixture.sv"))
            or ("[TEST_DONE]" in s and s.startswith("UVM_INFO"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#byteLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#byteLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text("task check_"+name[4:])
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#bytPrev")).to_be_disabled()
    plan = CASES[name]
    count=plan["steps"]
    expect(q("[data-byt-step]")).to_have_count(count)
    expect(q(".bytCount b")).to_have_text(["0"]*6)
    expect(host).not_to_contain_text("BYTE_CHECK")
    expect(q(".bytRow b[data-lane=diff]")).to_have_count(0)
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    for key, path in (("fixtureKey", "src/fixture.sv"), ("key", case["file"])):
        digest = hashlib.sha256(files[case[key]].read_bytes()).hexdigest()
        assert all("SOURCE "+path+" SHA256 "+digest in s for s in logs)
    q("#bytNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#bytPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    for button, flag, index in [("Diff","change",plan["diff"]),("Pred","pred",plan["pred"]),
                                ("Check","check",plan["check"]),("Result","report",count-1)]:
        q("#byt"+button).click()
        expect(host).to_have_attribute("data-"+flag, "true")
        expect(host).to_have_attribute("data-step", str(index))
    q("#bytFixture").click()
    expect(q("#dialog")).to_contain_text("class byte_test")
    expect(q("#dialog .lit").first).to_contain_text("189")
    expect(q("#dialog .lit").filter(has_text="BYTE_CHECK")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#bytRaw summary").click()
    q("#bytCalc summary").click()
    seen = [[], []]
    for i in range(count):
        q(f'[data-byt-step="{i}"]').click()
        assert host.get_attribute("data-step") == str(i)
        assert q("#bytNote").inner_text().strip()
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#bytRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                seen[j].append(text)
            box = q(".bytBox").nth(j)
            if name=="byt-repeat" and i in (5,6) and not j:
                expect(box).to_contain_text("没有第二次发布")
                expect(q("#bytRaw>div>div").first.locator("code")).to_have_count(0)
            if i==plan["check"] and j:
                expect(box).to_contain_text("检查失败")
            for idx,word,mir,preds,errors in plan["samples"]:
                if idx!=i:
                    continue
                actual = box.locator(".bytRow b").all_text_contents()
                assert "".join(actual[-2:])==word and "".join(actual[-4:-2])==(mir if j else word)
                diff = int(word[:2]!=mir[:2])+int(word[2:]!=mir[2:])
                expect(box.locator("[data-lane=diff]")).to_have_count(2*j*diff)
                writes=sum(step<i for step,*_ in plan["accepted"])
                assert box.locator(".bytCount b").all_text_contents()==list(map(str,[writes,preds if j else writes,j*errors]))
        for idx,old,data,mask in plan["accepted"]:
            if idx!=i:
                continue
            before=q(".bytStreams").inner_text()
            expect(q(f'[data-byt-mask="{mask}"]')).to_have_attribute("aria-pressed","true")
            for be in range(4):
                q(f'[data-byt-mask="{be}"]').click()
                expect(q("#bytAnswer")).to_contain_text("使能 "+format(be,"02b"))
                expect(q("#bytAnswer")).to_contain_text("算得 "+apply_lanes(old,data,be,name=="byt-repeat"))
            assert before==q(".bytStreams").inner_text() and host.get_attribute("data-step")==str(i)
    expect(q("#bytNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    expect(q(".bytBox").last).to_contain_text("BYTE_CHECK")
    expect(q(".bytBox").first).not_to_contain_text("BYTE_CHECK")
    q("#bytPrev").click()
    expect(host).to_have_attribute("data-step", str(count-2))
    q("#bytResult").click()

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
    q(f'#main[data-route="practice/{name}"] #byteLab[data-state=ready]').wait_for()
    expect(q("#byteLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, timeline, 4 masks per beat, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:4"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-byte-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-byte-review")
    links = page.locator('#main .article a[href*="#/practice/byt-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = {"fixtureKey": "class byte_test", "key": "task check_"}.get(field, "BYT_PIN ns=15")
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#byteLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#byteLab [role=alert]")).to_be_visible()
    expect(page.locator(".bytBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "bytelab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register bytelab and all three exercises first"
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
