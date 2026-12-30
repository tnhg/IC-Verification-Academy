"""Chrome regression for the stimulus editor, real simulation, exports and weekly work."""
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

# Share only the independent oracle and directed cases with the API regression.
from stimulus import DIRECTED, ROOT, verify_measurement


def visit(page, base, name):
    page.goto(base + "/#/stimulus/" + name)
    page.locator(f'#driveLab[data-id="{name}"][data-state="ready"]').wait_for()


def control(page, action):
    return page.locator(f'[data-d="{action}"]').first


def editor(page):
    """Read back visible inputs, including the three individual request bits."""
    return page.locator(".diRow").evaluate_all("""rs=>rs.map(row=>
      [...row.querySelectorAll('.logicBit, .reqMask, input')].map(el=>
        el.matches('input')?el.valueAsNumber:
        el.matches('.reqMask')?parseInt(el.textContent,2):Number(el.textContent)))""")


def local(page, key, name):
    return page.evaluate("([k,n])=>JSON.parse(localStorage.getItem('ic-academy.v1'))?.[k]?.[n]", [key, name])


def no_overflow(page):
    assert page.locator("body").evaluate("b=>b.scrollWidth<=b.clientWidth+1"), page.viewport_size


def download(page, action, name):
    with page.expect_download() as event:
        control(page, action).click()
    file = event.value
    assert file.suggested_filename == name
    return file.path().read_bytes().decode("utf-8")


def load_plan(page, name, rows, valid=True):
    blob = rows if isinstance(rows, bytes) else json.dumps({"id": name, "vectors": rows}).encode()
    page.locator("#driveImport").set_input_files(
        {"name": name+".json", "mimeType": "application/json", "buffer": blob})
    if valid:
        page.wait_for_function("""() => document.querySelector('#toast').textContent.includes('已载入')""")
        if not isinstance(rows, bytes):
            expect(page.locator(".diRow")).to_have_count(len(rows))
            assert editor(page) == rows
    else:
        expect(page.locator("#driveNotice")).to_contain_text("无法读取计划")


def check_fresh(page, fresh):
    indicator = page.locator("#driveFresh")
    expect(indicator).to_contain_text("一致" if fresh else "变更")
    for action in ("attach", "report"):
        assert control(page, action).is_enabled() == fresh, action


def submit(page, case, rows, edit_in_flight=False):
    """Pause a real request before forwarding it, to exercise an edit during the run."""
    name = case["id"]
    assert editor(page) == rows
    delayed = []
    if edit_in_flight:
        page.route("**/api/stimulus", lambda route: delayed.append(route), times=1)
    with page.expect_response("**/api/stimulus", timeout=60000) as received:
        if edit_in_flight:
            with page.expect_request("**/api/stimulus"):
                control(page, "run").click()
            assert control(page, "run").is_disabled()
            control(page, "bit").click()
            assert editor(page) != rows
            delayed.pop().continue_()
        else:
            control(page, "run").click()
    response = received.value
    result = response.json()
    assert response.ok, result
    assert response.request.post_data_json == {"id": name, "vectors": rows}
    page.locator("#driveRun:enabled").wait_for()
    verify_measurement(name, rows, result)
    assert local(page, "measured", name)["signature"] == result["signature"]
    expect(page.locator("#driveResult h2")).to_contain_text(f"{sum(map(bool, result['first']))} / 3")
    if edit_in_flight:
        check_fresh(page, False)
        control(page, "undo").click()
        assert editor(page) == rows
    check_fresh(page, True)
    return result


def generated(case, seed):
    """Unsigned xorshift32 with an explicit 32-bit mask, independent of JS coercion."""
    out = []
    for _ in case["starter"]:
        row = []
        for _, width, _ in case["signals"]:
            seed ^= (seed << 13) & 0xffffffff
            seed ^= seed >> 17
            seed ^= (seed << 5) & 0xffffffff
            row.append(seed & ((1 << width)-1))
        out.append(row)
    return out


def exercise_editor(page, case):
    name, rows = case["id"], case["starter"]
    assert editor(page) == rows
    assert control(page, "report").is_disabled() and control(page, "attach").is_disabled()
    assert control(page, "undo").is_disabled()
    control(page, "append").click()
    assert editor(page) == rows + [case["blank"]]
    control(page, "undo").click()
    control(page, "dup").click()
    assert editor(page) == [rows[0]] + rows
    control(page, "del").click()
    assert editor(page) == rows
    if case["project"] == "rr":
        for bit in (0, 1, 2):
            b = page.locator(f'[data-bit="{bit}"][data-i="0"]')
            b.click()
            assert b.get_attribute("aria-pressed") == "false"
            assert editor(page)[0][0] == 7 ^ (1 << bit)
            control(page, "undo").click()
    if case["project"] in ("ram", "pwm"):
        num = page.locator("#driveEditor input").first
        limit = int(num.get_attribute("max"))
        for bad in ("", "-1", "1.5", str(limit+1)):
            num.fill(bad)
            assert control(page, "run").is_disabled()
            expect(page.locator("#driveNotice")).to_contain_text("整数")
        num.fill(str(limit))
        assert editor(page)[0][1] == limit and control(page, "run").is_enabled()
        control(page, "undo").click()
        assert editor(page) == rows

    saved = download(page, "save", name+".json")
    assert json.loads(saved) == {"id": name, "vectors": rows}
    for bad_id, bad in (("other", rows), (name, []), (name, rows[:1]*13), (name, [[-1]]),
                        (name, b"{broken"), (name, b" "*4097)):
        control(page, "starter").click()
        load_plan(page, bad_id, bad, False)
        assert editor(page) == rows
    load_plan(page, name, rows[:1])
    assert control(page, "del").is_disabled()
    load_plan(page, name, rows[:1]*12)
    assert control(page, "append").is_disabled() and control(page, "dup").is_disabled()
    load_plan(page, name, saved.encode())
    expect(page.locator(".diRow")).to_have_count(len(rows))
    assert editor(page) == rows
    no_overflow(page)


def exercise_seed(page, case):
    seed = page.locator("#driveSeed")
    for bad in ("0", "1.5", "4294967296"):
        seed.fill(bad)
        control(page, "random").click()
        expect(page.locator("#driveNotice")).to_contain_text("随机种子")
        assert editor(page) == case["starter"]
    for value in (4294967295, 17, 2026):
        seed.fill(str(value))
        control(page, "random").click()
        assert editor(page) == generated(case, value)
        expect(page.locator("#driveSource")).to_contain_text("种子 "+str(value))
    control(page, "undo").click()
    assert seed.input_value() == "17" and editor(page) == generated(case, 17)
    control(page, "random").click()
    assert editor(page) == generated(case, 17)
    check_fresh(page, False)
    result = submit(page, case, generated(case, 17))
    report = download(page, "report", case["id"]+".md")
    assert "xorshift32 种子 17" in report and result["signature"] in report
    control(page, "bit").click()
    expect(page.locator("#driveSource")).to_contain_text("自编输入")
    check_fresh(page, False)
    control(page, "undo").click()
    check_fresh(page, True)


def display(case, value):
    return f"{value:03b}" if case["project"] == "rr" else str(value)


def check_chart(page, case, result):
    """Check displayed bits, levels and differences for all lanes, not just the summary."""
    vectors, trace = result["vectors"], result["trace"]
    expected = [("拍号", list(map(str, range(1, len(vectors)+1))), False)]
    for j, (name, bits, _) in enumerate(case["signals"]):
        values = [f"{r[j]:03b}" if name == "req" else str(r[j]) for r in vectors]
        expected.append((name, values, bits == 1))
    for j, name in enumerate(("原版", "A", "B", "C")):
        expected.append((name, [display(case, row[j]) for row in trace], case["output"][1] == 1))
    lanes = page.locator(".driveChart>div").evaluate_all("""rows=>rows.map(row=>[
        row.querySelector('b').textContent, [...row.querySelectorAll('button')].map(b=>
        [b.textContent, b.className.split(' '), b.getAttribute('aria-pressed')])])""")
    assert len(lanes) == len(expected)
    for lane, ((label, cells), (name, values, single)) in enumerate(zip(lanes, expected)):
        assert label == name and [cell[0] for cell in cells] == values, (label, cells, values)
        for i, (text, styles, pressed) in enumerate(cells):
            assert ("hi" in styles) == (single and text == "1"), (label, i, text, styles)
            assert ("lo" in styles) == (single and text == "0")
            assert ("delta" in styles) == (lane >= len(lanes)-3 and text != expected[-4][1][i])
            assert pressed == ("true" if i == 0 else "false")
    assert control(page, "prev").is_disabled()
    control(page, "next").click()
    check_cursor(page, case, result, 2)
    control(page, "prev").click()
    for j, first in enumerate(result["first"]):
        button = page.locator(".driveSummary button").nth(j)
        expect(button).to_contain_text(f"第 {first} 拍检出")
        button.click()
        check_cursor(page, case, result, first)
    for j, (label, hits) in enumerate(result["bins"]):
        button = page.locator(".driveBins button").nth(j)
        assert label in button.inner_text() and button.locator("b").inner_text() == f"{len(hits)} 次"
        assert button.is_enabled() == bool(hits)
        if hits:
            button.click()
            check_cursor(page, case, result, hits[0])
    page.locator(".driveChart>div").first.locator("button").last.click()
    assert control(page, "next").is_disabled()
    check_cursor(page, case, result, len(vectors))
    no_overflow(page)


def check_cursor(page, case, result, pos):
    time = result["sample0"] + 10*(pos-1)
    expect(page.locator(".driveCursor")).to_contain_text(f"第 {pos} 拍 · {time} ns")
    assert page.locator(".driveSamples b").all_text_contents() == [display(case, n) for n in result["trace"][pos-1]]
    selected = page.locator(".driveChart>div").first.locator(".selected")
    assert selected.inner_text() == str(pos)
    assert selected.evaluate("""b=>{
        const r=b.getBoundingClientRect(), label=b.parentNode.firstChild.getBoundingClientRect();
        return r.left>=label.right-1 && r.right<=b.closest('.driveScroll').getBoundingClientRect().right+1;
    }""")


def check_raw(page, name, result, short=False):
    for action, text in (("tb", result["tb"]), ("log", result["tool"]+"\n"+result["transcript"])):
        control(page, action).click()
        assert page.locator("dialog[open] pre.log").text_content() == text
        page.keyboard.press("Escape")
    file = name + ("-short" if short else "") + ".vcd"
    assert download(page, "vcd", file) == result["vcd"]


def check_report(page, case, result, note):
    name = case["id"]
    page.locator("#driveNote").fill(note)
    md = download(page, "report", name+".md")
    for field in ("simulatedAt", "tool", "commit", "sha", "signature"):
        assert result[field] in md
    assert note in md and "xorshift32" not in md
    plans = [json.loads(s) for s in re.findall(r"```json\n(.*?)\n```", md, re.S)]
    red = result["reduced"]
    assert len(plans) == 2
    table = []
    for j, sample in enumerate((result, red["replay"])):
        assert plans[j] == dict(id=name, vectors=sample["vectors"])
        for i, row in enumerate(sample["trace"]):
            data = [i+1] + ([red["keep"][i]] if j else []) + [sample["sample0"]+10*i]
            data += [display(case, n) for n in row]
            table.append("| "+" | ".join(map(str, data))+" |")
    assert re.findall(r"^\| \d+ .*$", md, re.M) == table
    return md.split("\n\n", 1)[1]


def check_work(page, case, result, template):
    name, week = case["id"], case["week"]
    note = f"{name} 第 {min(result['first'])} 拍首次不同"
    first = check_report(page, case, result, note+"，还要补充更多输入。")
    before = local(page, "works", week-1) or template
    control(page, "attach").click()
    updated = local(page, "works", week-1)
    assert updated.startswith(before) and updated.count(first) == 1
    control(page, "attach").click()
    assert local(page, "works", week-1) == updated
    # A shorter note is a distinct record even when it is a prefix of the old one.
    second = check_report(page, case, result, note)
    control(page, "attach").click()
    changed = local(page, "works", week-1)
    assert changed.startswith(updated) and second in changed[len(updated):]
    control(page, "attach").click()
    assert local(page, "works", week-1) == changed
    page.locator(f'.driveWrite a[href="#/weeks/{week}"]').click()
    expect(page.locator("#work")).to_have_value(changed)
    page.locator(f'.weekrefs a[href="#/stimulus/{name}"]').click()
    page.locator(f'#driveLab[data-id="{name}"][data-state="ready"]').wait_for()
    assert page.locator("#driveNote").input_value() == note
    check_fresh(page, True)


def exercise_case(page, base, case, template, width):
    name = case["id"]
    page.set_viewport_size({"width": width, "height": 840})
    visit(page, base, name)
    exercise_editor(page, case)
    starter = submit(page, case, case["starter"], edit_in_flight=True)
    assert not all(starter["first"]) and local(page, "wrong", name)
    assert page.locator(".driveSummary button:disabled").count() == starter["first"].count(None)
    exercise_seed(page, case)
    rows, first, keep = DIRECTED[case["project"]]
    load_plan(page, name, rows)
    check_fresh(page, False)
    page.reload()
    page.locator("#driveLab[data-state=ready]").wait_for()
    assert editor(page) == rows
    check_fresh(page, False)
    full = submit(page, case, rows)
    assert full["first"] == first and full["reduced"]["keep"] == keep
    assert local(page, "predict", name) and not local(page, "wrong", name)
    check_chart(page, case, full)
    check_raw(page, name, full)
    control(page, "short").click()
    replay = full["reduced"]["replay"]
    verify_measurement(name, [rows[i-1] for i in keep], replay)
    check_chart(page, case, replay)
    check_raw(page, name, replay, short=True)
    control(page, "short").click()
    check_work(page, case, full, template)
    control(page, "use").click()
    check_fresh(page, False)
    shortest = submit(page, case, replay["vectors"])
    assert shortest["first"] == replay["first"] and shortest["trace"] == replay["trace"]
    assert control(page, "short").count() == 0
    expect(page.locator(".driveReduce")).to_contain_text("无法缩短")
    no_overflow(page)
    print(f"PASS {name} {width}px: starter, seed, full and reduced runs, exports, weekly work", flush=True)


def main():
    sys.path.insert(0, str(ROOT))
    import server
    with tempfile.TemporaryDirectory() as tmp, server.make_server(0, Path(tmp)/"history") as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            with urlopen(base+"/api/library", timeout=15) as response:
                library = json.load(response)
            cases = library["stimulus"]
            assert len(cases) == 4 and {c["project"] for c in cases} == DIRECTED.keys()
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                page = browser.new_page()
                page.set_default_timeout(12000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                for case, width in zip(cases, (1320, 320, 360, 390)):
                    exercise_case(page, base, case, library["weeks"][case["week"]-1]["template"], width)
                assert not errors, errors
                browser.close()
        finally:
            srv.shutdown()
            thread.join()
    print("PASS all stimulus UI checks")


if __name__ == "__main__":
    main()
