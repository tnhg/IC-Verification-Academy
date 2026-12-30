"""Real HTTP and Chrome regression for all three factory exercises.

Run with python tests/factory_ui.py. The test reads the real course and log files,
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

# Schedule indices and final type choices, from the classroom requirements.
CASES = {
    "fac-type": dict(total=9, first=3, created=[1, 3, 4],
                     types=[["and", "add", "add"], ["and", "and", "add"]]),
    "fac-path": dict(total=10, first=2, created=[3, 4, 5],
                     types=[["add", "mul", "add"], ["add", "add", "add"]]),
    "fac-order": dict(total=11, first=2, created=[4, 5, 6],
                      types=[["add", "mul", "xor"], ["add", "xor", "xor"]]),
}
KEYS = set(CASES)
OPS = {"and": 6 & 3, "add": 6+3, "mul": 6*3, "xor": 6 ^ 3}


def raw_events(rows):
    return [s for s in rows if s.startswith(("FAC_", "RESULT ", "UVM_ERROR fixture.sv"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#factoryLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#factoryLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text("function void check_"+name[4:])
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#facPrev")).to_be_disabled()
    plan = CASES[name]
    count = plan["total"]
    expect(q("[data-fac-step]")).to_have_count(count)
    expect(q(".facRule")).to_have_count(0)
    expect(q(".facBox [data-type='']")).to_have_count(6)
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    for key, path in (("fixtureKey", "src/fixture.sv"), ("key", case["file"])):
        digest = hashlib.sha256(files[case[key]].read_bytes()).hexdigest()
        assert all("SOURCE "+path+" SHA256 "+digest in s for s in logs)
    q("#facNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#facPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    for button, flag, step in [("Diff", "change", plan["first"]), ("Call", "call", count-3),
                               ("Result", "report", count-1), ("Create", "create", plan["created"][1])]:
        q("#fac"+button).click()
        expect(host).to_have_attribute("data-"+flag, "true")
        expect(host).to_have_attribute("data-step", str(step))
    q("#facFixture").click()
    expect(q("#dialog")).to_contain_text("class factory_test")
    expect(q("#dialog .lit").first).to_contain_text("64")
    expect(q("#dialog .lit").filter(has_text="FAC_CREATE")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#facRaw summary").click()
    seen = [[], []]
    for i in range(count):
        q(f'[data-fac-step="{i}"]').click()
        assert host.get_attribute("data-step") == str(i)
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#facRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                seen[j].append(text)
            box = q(".facBox").nth(j)
            if j:
                assert box.get_attribute("data-changed") == str(i >= plan["first"]).lower()
            for k, site in enumerate(("ctrl", "left", "right")):
                typ = plan["types"][j][k]
                item = box.locator(f'[data-site="{site}"]')
                assert item.get_attribute("data-type") == (typ+"_tester" if i >= plan["created"][k] else "")
                assert item.locator("strong").inner_text() == (str(OPS[typ]) if i >= count-4+k else "—")
                if i == plan["created"][k] or i == count-4+k:
                    expect(item).to_have_attribute("data-active", "true")
                    picked = box.locator('.facRule[data-picked=true]')
                    if typ == "and":
                        expect(picked).to_have_count(0)
                    else:
                        expect(picked).to_contain_text(typ+"_tester")
            if i == plan["created"][1]:
                if name == "fac-type" and j:
                    expect(box.locator(".facAction")).to_contain_text("直接 new")
                if name == "fac-path":
                    expect(box.locator(".facRule").last).to_contain_text("env.left" if j else "env_h.left")
                if name == "fac-order":
                    expect(box.locator(".facRule").nth(1)).to_have_attribute("data-picked", "true")
                    expect(box.locator(".facRule").nth(1)).to_contain_text("env_h.*" if j else "env_h.left")
    expect(q("#facNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    expect(q(".facBox").last).to_contain_text("FAC_CHECK")
    expect(q(".facBox").first).not_to_contain_text("FAC_CHECK")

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
    q(f'#main[data-route="practice/{name}"] #factoryLab[data-state=ready]').wait_for()
    expect(q("#factoryLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, timeline, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:1"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-fac-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-fac-review")
    links = page.locator('#main .article a[href*="#/practice/fac-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = {"fixtureKey": "class and_tester", "key": "function void check_"}.get(field, "FAC_RULE ns=0 kind=type target=")
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#factoryLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#factoryLab [role=alert]")).to_be_visible()
    expect(page.locator(".facBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "factorylab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register factorylab and all three exercises first"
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
