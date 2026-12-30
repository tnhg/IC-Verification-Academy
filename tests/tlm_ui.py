"""Real HTTP and Chrome regression for all three TLM exercises.

Run with python tests/tlm_ui.py. The test reads the real course and log files,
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

# Queue contents after each operation, independently derived from the test plan.
QUEUES = {
    "tlm-peek": (["", "A5", "A53C", "3C", "", ""],
                 ["", "A5", "A53C", "A53C", "3C", "3C"]),
    "tlm-snapshot": (["", "A5", "A53C", "3C", "", ""],
                     ["", "A5", "3C3C", "3C", "", ""]),
    "tlm-full": (["", "A5", "A5", "", "3C", "", ""],
                 ["", "A5", "A5", "", "", "", ""]),
}
KEYS = set(QUEUES)
CHANGES = {"tlm-peek": 3, "tlm-snapshot": 1, "tlm-full": 4}
MISMATCHES = {"tlm-peek": 4, "tlm-snapshot": 3, "tlm-full": 5}
FAULT_READS = {"tlm-peek": ["A5", "A5"], "tlm-snapshot": ["3C", "3C"], "tlm-full": ["A5"]}


def raw_events(rows):
    return [s for s in rows if s.startswith(("TLM_", "RESULT ", "UVM_ERROR fixture.sv"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#tlmLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#tlmLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text("task check_"+name[4:])
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#tlmPrev")).to_be_disabled()
    count = len(QUEUES[name][0])
    expect(q("[data-tlm-step]")).to_have_count(count)
    expect(q(".tlmVerdict")).to_have_count(0)
    expect(q(".tlmLane span")).to_have_count(0)
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    for key, path in (("fixtureKey", "src/fixture.sv"), ("key", case["file"])):
        digest = hashlib.sha256(files[case[key]].read_bytes()).hexdigest()
        assert all("SOURCE "+path+" SHA256 "+digest in s for s in logs)
    q("#tlmNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#tlmPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    for button, flag, step in [("Diff", "change", CHANGES[name]), ("Mismatch", "mismatch", MISMATCHES[name]),
                               ("Result", "report", count-1), ("Read", "read", 3)]:
        q("#tlm"+button).click()
        expect(host).to_have_attribute("data-"+flag, "true")
        expect(host).to_have_attribute("data-step", str(step))
    q("#tlmFixture").click()
    expect(q("#dialog")).to_contain_text("class tlm_test")
    expect(q("#dialog .lit").first).to_contain_text("44")
    expect(q("#dialog .lit").filter(has_text="TLM_READ")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#tlmRaw summary").click()
    seen = [[], []]
    for i in range(count):
        q(f'[data-tlm-step="{i}"]').click()
        assert host.get_attribute("data-step") == str(i)
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#tlmRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                seen[j].append(text)
            box = q(".tlmBox").nth(j)
            changed = j == 1 and i >= CHANGES[name]
            assert box.get_attribute("data-changed") == str(changed).lower()
            queue = box.locator("[data-used]")
            values = queue.locator("span b").all_text_contents()
            assert "".join(values) == QUEUES[name][j][i], (name, i, j, values)
            assert queue.get_attribute("data-used") == str(len(values))
            if i == 2 and name == "tlm-snapshot":
                labels = queue.locator("span small").all_text_contents()
                assert labels == (["live", "live"] if j else ["副本 1", "副本 2"])
            expected = FAULT_READS[name] if j else ["A5", "3C"]
            n = int(i >= 3) + int(i >= count-2)
            assert box.locator("[data-reads] span b").all_text_contents() == expected[:n]
    expect(q("#tlmNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    expect(q(".tlmBox").last).to_contain_text("TLM_CHECK")
    expect(q(".tlmBox").first).not_to_contain_text("TLM_CHECK")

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
    q(f'#main[data-route="practice/{name}"] #tlmLab[data-state=ready]').wait_for()
    expect(q("#tlmLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, timeline, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:3"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-tlm-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-tlm-review")
    links = page.locator('#main .article a[href*="#/practice/tlm-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = {"fixtureKey": "class stamp", "key": "task check_"}.get(field, "TLM_OFFER ns=5 api=")
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#tlmLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#tlmLab [role=alert]")).to_be_visible()
    expect(page.locator(".tlmBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "tlmlab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register tlmlab and all three exercises first"
    with tempfile.TemporaryDirectory() as tmp:
        srv = server.make_server(0, Path(tmp))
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
                assert not errors, errors
                print("PASS source topic, job links and four independent evidence corruptions")
                browser.close()
        finally:
            srv.shutdown()
            srv.server_close()
            worker.join(timeout=5)


if __name__ == "__main__":
    main()
