"""Real HTTP and Chrome regression for all three randomization exercises.

Run with python tests/random_ui.py. The test reads the real course and log files,
uses an ephemeral local port and a temporary history, and never invokes XSim.
"""
from pathlib import Path
import hashlib
import re
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT = next(path for path in Path(__file__).resolve().parents if (path/"server.py").is_file())
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import server

KEYS = {"rnd-guard", "rnd-macro", "rnd-hook"}
ENDINGS = {
    "rnd-guard": (["34"], ["34", "DC"]),
    "rnd-macro": (["3C"], ["2A"]),
    "rnd-hook": (["52"], ["53"]),
}


def raw_events(rows):
    return [s for s in rows if s.startswith(("RND_", "RESULT ", "WARNING: File:",
                                             "UVM_WARNING rnd-", "UVM_ERROR fixture.sv"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#randomLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#randomLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text("extends byte_seq")
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#rndPrev")).to_be_disabled()
    expect(q("[data-rnd-event]")).to_have_count(10)
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    assert all(s.startswith("SOURCE src/fixture.sv SHA256 ") for s in logs)
    q("#rndNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#rndPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    q("#rndSolve").click()
    expect(host).to_have_attribute("data-solve", "true")
    if name == "rnd-macro":
        expect(q(".rndBox").last).to_contain_text("RNDFLD")
        expect(q(".rndBox").first).to_contain_text("post_randomize")
    if name == "rnd-guard":
        for j in (0, 1):
            expect(q(".rndBox").nth(j)).to_contain_text("求解失败")
    if name == "rnd-hook":
        for j in (0, 1):
            expect(q(".rndBox").nth(j)).to_contain_text("求解成功")
    q("#rndDiff").click()
    expect(host).to_have_attribute("data-change", "true")
    expect(q(".rndBox").last).to_have_attribute("data-changed", "true")
    if name == "rnd-hook":
        expect(q(".rndBox").last).to_contain_text("52 → 53")
    if name == "rnd-guard":
        expect(q(".rndBox").first).to_contain_text("主动阻止")
        expect(q(".rndBox").last).to_contain_text("已获授权")
    q("#rndPin").click()
    expect(host).to_have_attribute("data-pin-delta", "true")
    q("#rndFixture").click()
    expect(q("#dialog")).to_contain_text("class byte_monitor")
    expect(q("#dialog .lit").first).to_contain_text("92")
    expect(q("#dialog .lit").filter(has_text="RND_PIN")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#rndRaw summary").click()

    seen = [[], []]
    for i in range(10):
        q(f'[data-rnd-event="{i}"]').click()
        assert host.get_attribute("data-step") == str(i)
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#rndRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                seen[j].append(text)
            box = q(".rndBox").nth(j)
            pins = [re.fullmatch(r"RND_PIN ns=(\d+) data=(\w+) n=\d+", r).groups()
                    for r in seen[j] if r.startswith("RND_PIN ")]
            assert box.get_attribute("data-count") == str(len(pins))
            assert box.locator(".rndPins span").all_text_contents() == [v.upper()+" "+ns+" ns" for ns,v in pins]
            if i == 9:
                assert [v.upper() for ns, v in pins] == ENDINGS[name][j]
    expect(q("#rndNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    expect(q(".rndBox").last).to_contain_text("RND_CHECK")
    expect(q(".rndBox").first).not_to_contain_text("RND_CHECK")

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
    q(f'#main[data-route="practice/{name}"] #randomLab[data-state=ready]').wait_for()
    expect(q("#randomLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, pins, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:2"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-rnd-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-random-review")
    links = page.locator('#main .article a[href*="#/practice/rnd-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = "class packet" if field == "fixtureKey" else "RND_PIN ns=5 data="
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#randomLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#randomLab [role=alert]")).to_be_visible()
    expect(page.locator(".rndBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "randomlab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register randomlab and all three exercises first"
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
                for key in ("logKey", "faultLogKey", "fixtureKey"):
                    reject_damaged(browser, base, cases[0], key, errors)
                assert not errors, errors
                print("PASS source topic, job links and three independent evidence corruptions")
                browser.close()
        finally:
            srv.shutdown()
            srv.server_close()
            worker.join(timeout=5)


if __name__ == "__main__":
    main()
