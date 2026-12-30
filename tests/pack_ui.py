"""Real HTTP and Chrome regression for all three transaction packing exercises.

Run with python tests/pack_ui.py. The test reads the real course and log files,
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

# Reference frames are defined by the external SPI write layout, not by the UVM byte arrays.
CASES = {
    "pck-order": ("396","669",2,"configure"),
    "pck-align": ("001","0010",2,"clock_count"),
    "pck-swap": ("2A7","2A7",16,"read_fields"),
}
KEYS = set(CASES)


def decode(bits, layout):
    word = int(bits[:12],2)
    addr = (word >> 8) & 7
    data = word & 255
    if layout == "lsb":
        addr = int(format(addr,"03b")[::-1],2)
        data = int(format(data,"08b")[::-1],2)
    if layout == "data":
        addr, data = word & 7, (word >> 3) & 255
    return f"地址 {addr} · 数据 {data:02X}"


def raw_events(rows):
    return [s for s in rows if s.startswith(("PCK_", "RESULT ", "UVM_ERROR fixture.sv"))
            or ("[TEST_DONE]" in s and s.startswith("UVM_INFO"))]


def fit(page, name, step):
    assert page.evaluate("document.body.scrollWidth<=innerWidth+1"), (name, step, "document")
    assert page.locator("#packLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), (name, step, "lab")


def navigate(page, base, path):
    page.goto(base+"#/"+path)
    page.locator(f'#main[data-route="{path}"]').wait_for()


def verify_case(page, base, width, case, files, lesson):
    name, chapter = case["id"], case["lesson"]
    ok, fault, diff, fn = CASES[name]
    ref = format(int(ok,16),"012b")
    samples = [ref,format(int(fault,16),f"0{4*len(fault)}b")]
    count = 6+len(samples[1])
    q = page.locator
    navigate(page, base, "practice/"+name)
    host = q("#packLab")
    expect(host).to_have_attribute("data-state", "ready")
    expect(q("#predictCode")).to_contain_text(fn)
    expect(q("#prediction .feedback")).to_have_count(0)
    expect(q("#pckPrev")).to_be_disabled()
    expect(q("[data-pck-step]")).to_have_count(count)
    expect(q(".pckBits b")).to_have_text(["·"]*32)
    expect(host).not_to_contain_text("PACK_CHECK")
    expect(q("[data-pck-layout]")).to_have_count(0)
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey", "faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(s.encode()).hexdigest() for s in logs]
    raw = [s.splitlines() for s in logs]
    for key, path in (("fixtureKey", "src/fixture.sv"), ("key", case["file"])):
        digest = hashlib.sha256(files[case[key]].read_bytes()).hexdigest()
        assert all("SOURCE "+path+" SHA256 "+digest in s for s in logs)
    q("#pckNext").click()
    expect(host).to_have_attribute("data-step", "1")
    q("#pckPrev").click()
    expect(host).to_have_attribute("data-step", "0")
    for button, flag, index in [("Diff","change",diff),("Frame","frame",count-3),
                                ("Decode","decode",count-2),("Result","report",count-1)]:
        q("#pck"+button).click()
        expect(host).to_have_attribute("data-"+flag, "true")
        expect(host).to_have_attribute("data-step", str(index))
    q("#pckFixture").click()
    expect(q("#dialog")).to_contain_text("class pack_test")
    expect(q("#dialog .lit").first).to_contain_text("127")
    expect(q("#dialog .lit").filter(has_text="PACK_CHECK")).to_have_count(1)
    page.keyboard.press("Escape")
    q("#pckRaw summary").click()
    q("#pckCalc summary").click()
    seen = [[], []]
    for i in range(count):
        q(f'[data-pck-step="{i}"]').click()
        edge = i-2 if 3<=i<=count-4 else 0
        assert host.get_attribute("data-step") == str(i) and host.get_attribute("data-edge") == str(edge)
        assert q("#pckNote").inner_text().strip()
        fit(page, name, i)
        for j in (0, 1):
            for line in q("#pckRaw>div>div").nth(j).locator("code").all_text_contents():
                n, text = line.split("　", 1)
                assert text == raw[j][int(n)-1], (width, name, i, j, n, text)
                if edge:
                    assert text.startswith(f"PCK_PIN ns={5+10*edge} edge={edge} ")
                seen[j].append(text)
            box = q(".pckBox").nth(j)
            observed = samples[j][:max(0,i-2)]
            assert "".join(box.locator(".pckBits b").all_text_contents())==observed.ljust(16,"·")
            if i:
                assert "".join(box.locator(".pckBits i").all_text_contents())==ref+"–"*4
            bad = [k+1 for k,bit in enumerate(observed) if k>=12 or bit!=ref[k]]
            assert box.locator("[data-cell=bad] small").all_text_contents()==list(map(str,bad))
            fail = bool(bad or (i>=count-2 and j and name=="pck-swap"))
            assert box.get_attribute("data-bad")==str(fail).lower()
            if edge>12 and not j:
                expect(box).to_contain_text("本组已停止采样")
                expect(q("#pckRaw>div>div").first.locator("code")).to_have_count(0)
            if i==count-2:
                mode={"pck-order":"lsb","pck-align":"addr","pck-swap":"data"}[name] if j else "addr"
                expect(box).to_contain_text(decode(observed,mode).replace(" · ","，"))
                expect(box).to_contain_text("不符" if name=="pck-swap" and j else "相符")
        if i==count-3:
            before=q(".pckStreams").inner_text()
            for layout in ("addr", "data", "lsb"):
                control=q(f'[data-pck-layout="{layout}"]')
                control.click()
                expect(control).to_have_attribute("aria-pressed","true")
                expect(q("#pckAnswer strong")).to_have_text([decode(bits,layout) for bits in samples])
                fit(page, name, layout)
            assert before==q(".pckStreams").inner_text() and host.get_attribute("data-step")==str(i)
    expect(q("#pckNext")).to_be_disabled()
    assert seen == [raw_events(rows) for rows in raw], (width, name, "omitted or reordered raw rows")
    expect(q(".pckBox").last).to_contain_text("PACK_CHECK")
    expect(q(".pckBox").first).not_to_contain_text("PACK_CHECK")
    q("#pckPrev").click()
    expect(host).to_have_attribute("data-step", str(count-2))
    q("#pckResult").click()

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
    q(f'#main[data-route="practice/{name}"] #packLab[data-state=ready]').wait_for()
    expect(q("#packLab")).to_have_attribute("data-step", "0")
    print(f"PASS {width} {name} rows={len(seen[0])}+{len(seen[1])} fixture, jumps, timeline, 3 field layouts, predictions and course links", flush=True)


def check_course_links(page, base, cases):
    navigate(page, base, "source")
    page.locator('[data-action="topic:3"]').click()
    hrefs = page.locator('.lessonrow[href*="uvm-pack-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(hrefs) == {"#/lesson/"+case["lesson"] for case in cases}, hrefs
    navigate(page, base, "lesson/job-pack-review")
    links = page.locator('#main .article a[href*="#/practice/pck-"]').evaluate_all("els=>els.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+k for k in KEYS}, links


def reject_damaged(browser, base, case, field, errors):
    page = browser.new_page(viewport=dict(width=320, height=860))
    page.on("pageerror", lambda e: errors.append(str(e)))
    modified = []

    def damage(route):
        resp = route.fetch()
        data = resp.json()
        pattern = {"fixtureKey": "class pack_test", "key": "function void configure"}.get(field, "PCK_PIN ns=15")
        assert pattern in data["text"]
        data["text"] = data["text"].replace(pattern, pattern + "0", 1)
        modified.append(1)
        route.fulfill(response=resp, json=data)

    page.route("**/api/text/"+case[field], damage)
    navigate(page, base, "practice/"+case["id"])
    expect(page.locator("#packLab")).to_have_attribute("data-state", "error")
    expect(page.locator("#packLab [role=alert]")).to_be_visible()
    expect(page.locator(".pckBox")).to_have_count(0)
    assert modified
    fit(page, case["id"], "rejected "+field)
    page.close()


def main():
    library, files = server.library()
    cases = [c for c in library["exercises"] if c["runner"] == "packlab"]
    source = {row["id"]:row for row in library["source"]}
    assert {c["id"] for c in cases} == KEYS and len(cases) == 3, "Register packlab and all three exercises first"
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
