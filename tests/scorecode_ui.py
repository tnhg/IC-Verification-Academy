"""Exercise the scorecode UI on an existing local server. XSim is opt-in via --live."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = next(p for p in Path(__file__).resolve().parents if (p / "web" / "app.js").exists())
LAB = ROOT / "labs" / "scorecode"
ALL = "score-all"
ANSWERS = {"score-fire": 0, "score-predict": 300, "score-match": 13, "score-close": 1}
FIRST = dict(zip((*ANSWERS, ALL), (3, 5, 6, 18, 5)))
PAGES = tuple(FIRST)
API = "/api/scorecode"
LIVE_TIMEOUT = 600000
ROWS, WINDOWS = 74, 19


def record(page):
    return page.evaluate("() => JSON.parse(localStorage.getItem('ic-academy.v1') || '{}')")


def state(page, key, name):
    return record(page).get(key, {}).get(name)


def progress(page):
    saved = record(page)
    return {name: {k: saved.get(k, {}).get(name) for k in ("scoreRuns", "predict", "wrong")}
            for name in PAGES}


def fits(page):
    w = page.evaluate("""() => [document.documentElement.clientWidth, document.documentElement.scrollWidth,
                                document.body.clientWidth, document.body.scrollWidth]""")
    assert w[1] <= w[0]+1 and w[3] <= w[2]+1, (page.url, w)


def wait_lab(page, name, status="ready"):
    page.locator(f'#scoreLab[data-id="{name}"][data-state="{status}"]').wait_for()
    parts = page.locator("#scParts a").evaluate_all("els => els.map(e=>e.getAttribute('href'))")
    assert len(parts) == 5 and set(parts) == {"#/scorecode/" + k for k in PAGES}, parts
    assert page.locator("#scCode").count() == int(name != ALL)
    fits(page)


def visit(page, base, name, width):
    page.set_viewport_size({"width": width, "height": 720 if width < 800 else 920})
    page.goto(base + "/#/scorecode/" + name)
    wait_lab(page, name)


def follow(page, name, status="ready"):
    page.locator(f'#scParts a[href="#/scorecode/{name}"]').click()
    wait_lab(page, name, status)


def reveal(page, selector):
    # Clicking native summaries matters on mobile. Do not force-click hidden buttons.
    button = page.locator(selector)
    for _ in range(4):
        closed = button.locator("xpath=ancestor::details[not(@open)]")
        if not closed.count():
            break
        closed.first.locator(":scope > summary").click()
    expect(button).to_be_visible()
    return button


def download(page, selector, suffix):
    with page.expect_download() as d:
        reveal(page, selector).click()
    artifact = d.value
    assert artifact.suggested_filename.endswith(suffix), artifact.suggested_filename
    return artifact.path().read_bytes().decode("utf-8")


def check_source(page, body):
    expect(page.locator("dialog[open]")).to_be_visible()
    source = download(page, "#scDownload", ".sv")
    assert body["source"] == source == page.locator("dialog[open] pre.log").text_content()
    assert sha256(source.encode("ascii")).hexdigest() == body["sha"]
    assert body["sha"] in page.locator("dialog[open]").text_content()
    count = 4 if body["id"] == ALL else 1
    assert source.count("// BEGIN STUDENT") == source.count("// END STUDENT") == count
    if count == 4:
        for k in ANSWERS:
            assert source.count("// BEGIN STUDENT " + k) == source.count("// END STUDENT " + k) == 1
    fits(page)
    page.keyboard.press("Escape")
    expect(page.locator("dialog[open]")).to_have_count(0)


def post(page, endpoint, selector, payload, status=200, timeout=18000):
    with page.expect_response("**" + API + endpoint, timeout=timeout) as event:
        reveal(page, selector).click()
    response = event.value
    assert response.request.method == "POST"
    assert response.request.post_data_json == payload, response.request.post_data_json
    assert response.status == status, (endpoint, status, response.status, response.text()[:250])
    return response.json()


def request(name, draft, mode):
    if name == ALL:
        return "/combined", {"parts":draft, "mode":mode}
    return ("/preview" if mode == "preview" else ""), {"id":name, "code":draft}


def preview(page, name, draft, reference=None):
    before = progress(page)
    path, payload = request(name, draft, "preview")
    body = post(page, path, "#scPreview", payload)
    assert body["id"] == name
    if reference:
        assert body["sha"] == reference["sha"] and body["source"] == reference["source"]
    expect(page.locator("dialog[open] h2")).to_contain_text("尚未编译")
    check_source(page, body)
    assert progress(page) == before
    return body


def reference_queues(log):
    """Reconstruct from PIN lines alone. An erroneous scoreboard's OBS is not the oracle."""
    pairs = {}
    queue = []
    for line in log.splitlines():
        if not line.startswith("PIN "):
            continue
        _, n, ns, group, opening, closing, gate, tag, a, b, reply, out_tag, total = line.split()
        assert int(n) == len(pairs)+1 and int(ns) == 10*int(n)-5
        if opening == "1":
            queue.clear()
        before = queue.copy()
        if reply == "1" and queue:
            queue.pop(0)
        if gate == "111":
            queue.append(f"{tag}/{int(a)+int(b)}")
        pairs[int(n)] = {"before":before,"after":queue.copy()}
    assert len(pairs) == ROWS
    assert pairs[5] == {"before":["1/300"], "after":["1/300","2/13"]}
    assert pairs[6] == {"before":["1/300","2/13"], "after":["2/13","3/510"]}
    assert pairs[18] == {"before":["1/24"], "after":["1/24"]}
    assert pairs[19]["before"] == [] and pairs[28] == {"before":[], "after":["1/48"]}
    return pairs


def wires(page, name):
    controls = page.locator("#scWires [data-wire]")
    assert controls.evaluate_all("els=>els.map(x=>x.dataset.wire)") == ["cmd", "rsp", "close"]
    active = page.locator('#scWires [aria-pressed="true"]')
    initial = {"score-match":"rsp", "score-close":"close"}.get(name, "cmd")
    expect(active).to_have_attribute("data-wire", initial)
    frame = (LAB/"classroom.sv.in").read_text("ascii")
    for key, names, lesson in (("cmd", ("cmd_ap", "cmd_in", "write_cmd"),"uvm-analysis"),
                               ("rsp", ("rsp_ap", "rsp_in", "write_rsp"),"uvm-fifo"),
                               ("close", ("clean","OBS","check_phase"),"uvm-report")):
        button = reveal(page, f'#scWires [data-wire="{key}"]')
        button.click()
        expect(active).to_have_attribute("data-wire", key)
        view = page.locator("#scPath").inner_text()
        assert all(name in view for name in names), (key, view)
        sample = page.locator("#scPath pre").text_content()
        assert " ".join(sample.split()) in " ".join(frame.split()), sample
        assert page.locator("#scPath a").get_attribute("href") == "#/lesson/" + lesson
        fits(page)
    page.locator(".scFlow > summary").click()


def detail(page, result, n):
    d = page.locator("#scDetail")
    expect(d).to_have_attribute("data-n", str(n))
    row = result["rows"][n-1]
    assert row["n"] == n and row["ns"] == 10*n-4
    selected = page.locator('#scResult [data-beat][aria-pressed="true"]')
    assert selected.count() == 1 and selected.get_attribute("data-beat") == str(n)
    assert page.locator("#scSuite").input_value() == row["suite"]
    text = d.inner_text()
    assert f"PIN {row['ns']-1} ns → OBS {row['ns']} ns" in text, (n, text)
    assert d.locator("pre").text_content() == row["input"]
    previous = result["rows"][n-2] if n > 1 else None
    same = previous and not previous["closing"]
    assert ("上拍实测" if same else "新窗口") in text, (n,text)
    observed = d.locator(".scValues > div:not(:first-child)").evaluate_all("""lines=>lines.map(line=>
       [...[...line.children].map(c=>c.textContent), line.classList.contains('scDiff')])""")
    expected = []
    for i, field in enumerate(result["fields"]):
        last = previous["actual"][i] if same else "—"
        want, got = row["expected"][i], row["actual"][i]
        expected.append([field,last,want,got + (" ≠" if got != want else ""),got != want])
    assert observed == expected, (n,observed,expected)
    ledger = d.locator("#scLedger")
    assert ledger.count() == 1
    expect(ledger).to_contain_text("推算")
    got_queues = ledger.locator("[data-queue]").evaluate_all("""boxes => Object.fromEntries(boxes.map(box=>
      [box.dataset.queue, [...box.querySelectorAll("span[data-item]")].map(x=>x.dataset.item)]))""")
    expected_queues = reference_queues(result["log"])[n]
    assert got_queues == expected_queues, (result["id"], n, got_queues, expected_queues)
    assert page.locator("#scPrev").is_disabled() == (n == 1)
    assert page.locator("#scNext").is_disabled() == (n == result["total"])
    return text


def check_result(page, result, origin):
    name = result["id"]
    root = page.locator(f'#scResult[data-origin="{origin}"]')
    expect(root).to_be_visible()
    rows = result["rows"]
    assert len(rows) == result["total"] == ROWS
    assert sum(bool(r["closing"]) for r in rows) == result["windows"] == WINDOWS
    different = [r["n"] for r in rows if r["actual"] != r["expected"]]
    assert result["first"] == (different[0] if different else None)
    assert result["passed"] == ROWS - len(different)
    assert result["log"].count("\nPIN ") == result["log"].count("\nOBS ") == ROWS
    assert sha256(result["source"].encode("ascii")).hexdigest() == result["sha"]
    assert result["log"].startswith(f"LAB {name} SHA256 {result['sha']}\n")
    first = result["first"] or 1
    detail(page, result, first)
    if name == ALL and origin == "starter":
        expect(root).to_contain_text("收尾判对 19 / 19")
        expect(root).to_contain_text("仍有 10 拍")
    assert root.locator(".scBad").count() == len(different)
    assert root.locator(".scOk").count() == ROWS - len(different)
    if first > 1:
        page.locator("#scPrev").click()
        detail(page, result, first-1)
        page.locator("#scNext").click()
        detail(page, result, first)
    beats = root.locator("[data-beat]").evaluate_all("els=>els.map(e=>Number(e.dataset.beat))")
    assert beats == list(range(1, ROWS + 1)), beats
    for n in (1, 3, 5, 6, 12, 18, 19, 28, 49, 63, 68, ROWS):
        reveal(page, f'#scResult [data-beat="{n}"]').click()
        detail(page, result, n)
    assert page.locator("#scNext").is_disabled()
    page.locator("#scPrev").click()
    detail(page, result, ROWS-1)
    page.locator("#scSuite").select_option(index=4)
    detail(page, result, 15)
    if result["first"]:
        page.locator("#scFirst").click()
        detail(page, result, result["first"])
    else:
        assert not page.locator("#scFirst").count()
        page.locator('#scResult [data-beat="18"]').click()
        expect(page.locator("#scDetail")).to_contain_text("FAIL")
        assert not page.locator("#scDetail .scDiff").count()
    page.locator("#scSource").click()
    check_source(page, result)
    page.locator("#scLog").click()
    log = download(page, "#scSaveLog", ".log")
    assert log == result["log"] == page.locator("dialog[open] pre.log").text_content()
    fits(page)
    page.keyboard.press("Escape")
    expect(page.locator("dialog[open]")).to_have_count(0)
    fits(page)


def archive(page, name, mode):
    before = progress(page)
    selector = "#scArchive" if mode == "starter" else "#scSolutionLog"
    result = post(page, "/archive", selector, {"id":name,"mode":mode})
    assert result["mode"] == mode and result["id"] == name
    assert result["first"] == (FIRST[name] if mode == "starter" else None)
    assert result["log"] == (LAB/"logs"/f"{name}.{mode}.log").read_bytes().decode("utf-8")
    check_result(page, result, mode)
    assert not page.locator("#scReport").is_visible()
    assert not page.locator("#scAttach").count()
    expect(page.locator("#scVersion")).to_contain_text("归档")
    assert progress(page) == before, "Archive access changed run history or exercise credit"
    return result


def hand(page, name):
    before = progress(page)
    box = page.locator("#scAnswer")
    feedback = page.locator("#scFeedback")
    for answer, phrase in (("-1", "非负整数"),(ANSWERS[name]+1,"再试一次"),(ANSWERS[name],"算对了")):
        box.fill(str(answer))
        if phrase == "算对了":
            box.press("Enter")
        else:
            page.locator("#scCheck").click()
        text = feedback.inner_text()
        assert phrase in text, (name, answer, text)
        assert ("right" in feedback.get_attribute("class").split() if feedback.get_attribute("class") else False) == (phrase == "算对了")
        assert progress(page) == before
        fits(page)


def flush(page):
    page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")


def delayed_preview(page, case):
    """Pause real requests before transmission, edit, then release. No API mocking."""
    box = page.locator("#scCode")
    for sent, status in (("#1;", 400), (case["starter"], 200)):
        pending = []
        url = "**" + API + "/preview"
        page.route(url, lambda route: pending.append(route), times=1)
        box.fill(sent)
        with page.expect_request(url):
            page.locator("#scPreview").click()
        box.fill(case["solution"])
        with page.expect_response(url) as event:
            pending.pop().continue_()
        response = event.value
        assert response.status == status and response.request.post_data_json["code"] == sent
        assert ("error" in response.json()) == (status == 400)
        flush(page)
        assert box.input_value() == case["solution"]
        assert not page.locator("#scError").text_content().strip()
        assert not page.locator("dialog[open]").count()
    print("PASS delayed invalid and valid previews left edited draft untouched", flush=True)


def draft_for(case):
    return "// 我的练习 " + case["id"] + "\n" + case["solution"]


def single(page, base, case, width):
    name = case["id"]
    visit(page, base, name, width)
    wires(page, name)
    box = page.locator("#scCode")
    assert box.input_value() == case["starter"]
    hand(page, name)
    starter = archive(page, name, "starter")
    preview(page, name, case["starter"], starter)
    if name == "score-fire":
        delayed_preview(page, case)
    box.fill("  #1;")
    post(page, "/preview", "#scPreview", {"id":name, "code":"  #1;"}, status=400)
    expect(page.locator("#scError")).to_contain_text("第 1 行第 3 列")
    assert not page.locator("dialog[open]").count()
    page.locator("#scStarter").click()
    expect(box).to_have_value(case["starter"])
    page.locator("#scUndo").click()
    expect(box).to_have_value("  #1;")
    box.press("Control+a")
    page.locator('[data-snippet="0"]').click()
    assert box.input_value().rstrip("\n") == case["keys"][0]
    box.press("Control+z")
    expect(box).to_have_value("  #1;")
    box.fill("x"*640)
    box.press("Control+End")
    page.locator('[data-snippet="0"]').click()
    expect(page.locator("#scError")).to_contain_text("640")
    assert box.input_value() == "x"*640
    saved = draft_for(case)
    box.fill(saved)
    expect(page.locator("#scSaved")).to_contain_text("已保存")
    page.wait_for_function("""([name, value]) =>
        JSON.parse(localStorage.getItem('ic-academy.v1')).scoreDrafts?.[name] === value""",
        arg=[name, saved])
    page.reload()
    wait_lab(page, name)
    assert box.input_value() == saved and not page.locator("#scResult[data-origin]").is_visible()
    solution = archive(page, name, "solution")
    preview(page, name, saved, solution)
    assert box.input_value() == saved and state(page, "scoreDrafts", name) == saved
    print(f"PASS {name} {width}px hand estimates, archives, preview, downloads, undo and reload", flush=True)


def delayed_combined(page, cases, parts):
    """Navigate away before a real combined preview returns, then reopen the combined form."""
    name = "score-predict"
    path = "**" + API + "/combined"
    pending = []
    page.route(path, lambda route:pending.append(route), times=1)
    with page.expect_request(path):
        page.locator("#scPreview").click()
    follow(page, name)
    page.locator("#scCode").fill(cases[name]["starter"])
    follow(page, ALL)
    with page.expect_response(path) as event:
        pending.pop().continue_()
    assert event.value.ok
    assert event.value.request.post_data_json == {"mode":"preview", "parts":parts}
    event.value.json()
    flush(page)
    assert page.locator("dialog[open]").count() == 0
    assert state(page, "scoreDrafts", name) == cases[name]["starter"]
    mixed = {**parts, name:cases[name]["starter"]}
    different = preview(page, ALL, mixed)
    assert "pred = scratch;" in different["source"]
    follow(page, name)
    page.locator("#scCode").fill(parts[name])
    follow(page, ALL)


def combined(page, base, cases):
    visit(page, base, ALL, 320)
    wires(page, ALL)
    parts = {k:draft_for(c) for k,c in cases.items()}
    assert page.locator("#scCombined pre").all_text_contents() == list(parts.values())
    assert not page.locator("#scAnswer").count()
    starter = archive(page, ALL, "starter")
    assert "push_front(" in starter["source"] and "pop_back(" in starter["source"]
    solution = archive(page, ALL, "solution")
    assert all(state(page, "scoreDrafts", k) == draft for k,draft in parts.items())
    preview(page, ALL, parts, solution)
    delayed_combined(page, cases, parts)
    page.reload()
    wait_lab(page, ALL)
    preview(page, ALL, parts, solution)
    print("PASS score-all 320px, four actual drafts, stale preview, and both control archives", flush=True)


def tabs(page, base, cases):
    """Changing one draft in another tab must invalidate an older source preview."""
    before = progress(page)
    other = page.context.new_page()
    faults = []
    other.on("pageerror", lambda error: faults.append(str(error)))
    other.set_default_timeout(15000)
    try:
        visit(other, base, "score-fire", 320)
        other.get_by_role("button", name="深色模式").click()
        fits(other)
        pending = []
        url = "**" + API + "/combined"
        page.route(url, lambda r:pending.append(r), times=1)
        with page.expect_request(url):
            page.locator("#scPreview").click()
        other.locator("#scStarter").click()
        cell = page.locator("#scCombined pre").first
        expect(cell).to_have_text(cases["score-fire"]["starter"])
        with page.expect_response(url) as event:
            pending.pop().continue_()
        assert event.value.ok
        event.value.json()
        flush(page)
        assert not page.locator("dialog[open]").count()
        other.locator("#scUndo").click()
        expect(cell).to_have_text(draft_for(cases["score-fire"]))
        assert progress(page) == before
        other.get_by_role("button", name="浅色模式").click()
        assert not faults, faults
    finally:
        other.close()
    print("PASS paired tabs, live draft synchronization and stale combined preview", flush=True)


def save_run(directory, name, body):
    if directory is None:
        return
    directory.mkdir(parents=True, exist_ok=True)
    for field, ext in (("source", ".sv"),("log", ".log")):
        with (directory / (name + ext)).open("xb") as file:
            file.write(body[field].encode("utf-8"))


def live(page, base, cases, artifacts):
    """One incorrect single run, then two correct builds. Temporary browser storage only."""
    name = "score-fire"
    visit(page, base, name, 360)
    case = cases[name]
    box = page.locator("#scCode")
    page.locator("#scStarter").click()
    assert box.input_value() == case["starter"]
    print("RUN XSim, edit a single submission in flight", flush=True)
    with page.expect_response("**" + API, timeout=LIVE_TIMEOUT) as event:
        page.locator("#scRun").click()
        wait_lab(page, name, "running")
        assert page.locator("#scRun").is_disabled()
        box.fill(draft_for(case))
        follow(page, "score-match")
        follow(page, name, "running")
    response = event.value
    assert response.ok and response.request.post_data_json == {"id":name,"code":case["starter"]}
    failed = response.json()
    save_run(artifacts, name + ".starter", failed)
    wait_lab(page, name)
    assert failed["first"] == FIRST[name]
    check_result(page, failed, "judge")
    assert box.input_value() == draft_for(case)
    assert state(page, "wrong", name) and not state(page, "predict", name)
    expect(page.locator("#scReport")).to_be_disabled()
    expect(page.locator("#scAttach")).to_be_disabled()
    expect(page.locator("#scVersion")).to_contain_text("草稿已改")
    page.locator("#scStarter").click()
    expect(page.locator("#scReport")).to_be_enabled()
    page.locator("#scUndo").click()
    expect(page.locator("#scReport")).to_be_disabled()
    assert box.input_value() == draft_for(case)

    for label in (name, ALL):
        visit(page, base, label, 360 if label != ALL else 1320)
        before = progress(page)
        print("RUN XSim solution", label, flush=True)
        parts = {k:draft_for(c) for k,c in cases.items()}
        path, payload = request(label, parts if label == ALL else parts[label], "judge")
        result = post(page, path, "#scRun", payload, timeout=LIVE_TIMEOUT)
        save_run(artifacts, label + ".solution", result)
        wait_lab(page, label)
        assert result["id"] == label and result["first"] is None, result.get("error")
        check_result(page, result, "judge")
        assert state(page, "predict", label) and not state(page, "wrong", label)
        assert state(page, "scoreRuns", label)["sha"] == result["sha"]
        now = progress(page)
        assert all(before[k] == now[k] for k in PAGES if k != label)
        report = download(page, "#scReport", ".md")
        assert all(s in report for s in (result["sha"], result["simulatedAt"], "xvlog -sv", "xsim sim"))
        assert report.count(" | 一致 |") == ROWS
        for row in result["rows"]:
            assert f"| {row['n']} | {row['ns']} | {row['input'].replace(chr(10),' / ')} |" in report
        key = str((7 if label == ALL else cases[name]["week"]) - 1)
        page.locator("#scAttach").click()
        text = state(page, "works", key)
        assert text.count(report) == 1
        page.locator("#scAttach").click()
        assert state(page, "works", key) == text
        page.reload()
        wait_lab(page, label)
        expect(page.locator("#scReport")).to_be_enabled()
        assert state(page, "scoreRuns", label)["sha"] == result["sha"]
        archive(page, label, "starter")
        assert progress(page) == now
        page.locator("#scBack").click()
        expect(page.locator("#scResult")).to_have_attribute("data-origin", "judge")
        expect(page.locator("#scReport")).to_be_enabled()
        page.reload()
        wait_lab(page, label)
        expect(page.locator("#scReport")).to_be_enabled()
    follow(page, "score-close")
    page.locator("#scCode").fill(cases["score-close"]["starter"])
    follow(page, ALL)
    expect(page.locator("#scReport")).to_be_disabled()
    follow(page, "score-close")
    page.locator("#scCode").fill(parts["score-close"])
    follow(page, ALL)
    expect(page.locator("#scReport")).to_be_enabled()
    print("PASS live wrong/correct, combined progress isolation, Markdown and stale guards", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=38180, help="Port on 127.0.0.1")
    parser.add_argument("--live", action="store_true", help="Also submit three full XSim jobs")
    parser.add_argument("--artifacts", type=Path, help="With --live, retain source and XSim logs in a new directory")
    args = parser.parse_args()
    if args.artifacts is not None and (not args.live or args.artifacts.exists()):
        parser.error("--artifacts requires --live and a new output directory")
    base = f"http://127.0.0.1:{args.port}"
    with urlopen(base+"/api/library", timeout=30) as response:
        library = json.load(response)
    cases = {c["id"]: c for c in library["scorecode"] if c["id"] in ANSWERS}
    assert list(cases) == list(ANSWERS)
    assert all(c["total"] == ROWS and c["windows"] == WINDOWS for c in cases.values())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(15000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        jobs = []
        def observe(req):
            if req.method == "POST" and (req.url == base+API or
                    req.url == base+API+"/combined" and req.post_data_json["mode"] == "judge"):
                jobs.append(req.url)
        page.on("request", observe)
        try:
            visit(page, base, ALL, 1320)
            original = progress(page)
            assert not any(v for group in original.values() for v in group.values())
            untouched = {k:c["starter"] for k,c in cases.items()}
            assert page.locator("#scCombined pre").all_text_contents() == list(untouched.values())
            assert page.locator("#scCombined").inner_text().count("仍是带错示例") == 4
            preview(page, ALL, untouched)
            assert not any(state(page, "scoreDrafts", k) for k in cases)
            for case, width in zip(cases.values(), (320, 1320, 360, 390)):
                single(page, base, case, width)
            combined(page, base, cases)
            tabs(page, base, cases)
            assert progress(page) == original and not jobs
            if args.live:
                live(page, base, cases, args.artifacts)
                assert jobs == [base+API, base+API, base+API+"/combined"], jobs
            assert not errors, errors
        finally:
            context.close()
            browser.close()
    print("PASS scorecode browser checks,", len(jobs), "live XSim jobs")


if __name__ == "__main__":
    main()
