"""Playwright regression for the UVM methods workshop, with two real XSim runs by default."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT/"labs/methods"
FIRST = {"write-copy": 2, "write-compare": 2, "write-keep": 1, "write-reply": 1}


def visit(page, base, name):
    page.goto(base+"/#/methods/"+name)
    page.locator(f'#methodLab[data-id="{name}"][data-state="ready"]').wait_for()


def no_overflow(page):
    assert page.locator("body").evaluate("b=>b.scrollWidth<=b.clientWidth+1"), page.viewport_size


def state(page, key, name):
    return page.evaluate("""([key,name])=>{
      const record=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}');
      return record[key]?.[name]
    }""", [key, name])


def download(page, selector, name):
    with page.expect_download() as event:
        page.locator(selector).click()
    file = event.value
    assert file.suggested_filename == name
    return file.path().read_bytes().decode("utf-8")


def check_source(page, result):
    page.locator("#methodDownload").wait_for()
    source = download(page, "#methodDownload", "work.sv")
    assert source == page.locator("dialog[open] pre.log").text_content() == result["source"]
    assert sha256(source.encode("ascii")).hexdigest() == result["sha"]
    assert result["sha"] in page.locator("dialog[open] .mHash").text_content()
    assert source.count("// BEGIN STUDENT") == source.count("// END STUDENT") == 1
    no_overflow(page)
    page.keyboard.press("Escape")


def check_exports(page, result):
    page.locator("#mSource").click()
    check_source(page, result)
    page.locator("#mLog").click()
    log = download(page, "#methodLogDownload", result["id"]+".log")
    assert log == page.locator("dialog[open] pre.log").text_content() == result["log"]
    assert log.startswith(f"LAB {result['id']} SHA256 {result['sha']}\n")
    assert log.count("\nOBS ") == result["total"]
    assert log.count("\nUVM_ERROR ") == 1 + int(bool(result["first"]))  # summary plus possible CONTENT
    no_overflow(page)
    page.keyboard.press("Escape")


def inspect_row(page, result, n):
    row = result["rows"][n-1]
    selected = page.locator('[data-m-row][aria-pressed="true"]')
    assert selected.count() == 1 and selected.get_attribute("data-m-row") == str(n)
    assert f"第 {n} 项 · {row['ns']} ns" in page.locator("#mDetail").inner_text()
    assert page.locator("#mDetail .mInput").text_content() == row["input"]
    expected = []
    for field, want, got in zip(result["fields"], row["expected"], row["actual"]):
        expected.append([field, want, got, "一致" if want == got else "不同", want != got])
    actual = page.locator(".mTable>div:not(:first-child)").evaluate_all("""rows=>rows.map(row=>
      [...[...row.children].map(x=>x.textContent),row.classList.contains('mFail')])""")
    assert actual == expected, (result["id"], n, actual, expected)
    assert page.locator('[data-m-step="-1"]').is_disabled() == (n == 1)
    assert page.locator('[data-m-step="1"]').is_disabled() == (n == result["total"])


def check_result(page, result, code):
    mode = result.get("mode")
    title = {"starter": "示例归档", "solution": "参考归档", None: "我的实测"}[mode]
    expect(page.locator(".mBox h3")).to_have_text(f"{title} · {result['passed']} / {result['total']} 通过")
    assert page.locator(".mBox details pre").text_content() == code
    assert page.locator(".mRows .mOk").count() == result["passed"]
    assert page.locator(".mRows .mBad").count() == result["total"]-result["passed"]
    inspect_row(page, result, result["first"] or 1)
    for n in range(1, result["total"]+1):
        page.locator(f'[data-m-row="{n}"]').click()
        inspect_row(page, result, n)
    page.locator('[data-m-step="-1"]').click()
    inspect_row(page, result, result["total"]-1)
    if result["first"]:
        page.locator("#methodFirst").click()
        inspect_row(page, result, result["first"])
    else:
        assert page.locator("#methodFirst").count() == 0
    check_exports(page, result)
    no_overflow(page)


def archive(page, case, mode):
    if mode == "solution":
        page.locator(".mGuides summary").last.click()
    with page.expect_response("**/api/methods/archive") as response:
        page.locator("#methodArchive" if mode == "starter" else "#methodSolutionLog").click()
    data = response.value.json()
    assert response.value.ok and data["mode"] == mode
    assert data["log"] == (LAB/"logs"/f"{case['id']}.{mode}.log").read_text("utf-8")
    assert data["first"] == (FIRST[case["id"]] if mode == "starter" else None)
    check_result(page, data, case[mode])
    expect(page.locator("#methodVersion")).to_contain_text("归档")
    assert not page.locator("[data-m-report]").count()
    return data


def preview(page, name, code, reference):
    with page.expect_response("**/api/methods/preview") as response:
        page.locator("#methodPreview").click()
    data = response.value.json()
    assert response.value.request.post_data_json == {"id": name, "code": code}
    assert response.value.ok and data["source"] == reference["source"]
    expect(page.locator("dialog[open] h2")).to_contain_text("尚未编译")
    check_source(page, data)


def changed_during_preview(page, case):
    """Delay transmission, then forward unchanged to the real preview endpoint."""
    box = page.locator("#methodCode")
    for code, status in (("#1;", 400), (case["starter"], 200)):
        pending = []
        page.route("**/api/methods/preview", lambda route: pending.append(route), times=1)
        box.fill(code)
        with page.expect_request("**/api/methods/preview"):
            page.locator("#methodPreview").click()
        box.fill(case["solution"])
        with page.expect_response("**/api/methods/preview") as event:
            pending.pop().continue_()
        assert event.value.status == status and event.value.request.post_data_json["code"] == code
        response = event.value.json()
        assert ("error" in response) == (status == 400)
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
        assert box.input_value() == case["solution"]
        assert not page.locator("#methodError").text_content()
        assert not page.locator("dialog[open]").count()
    print("PASS delayed 400 and 200 previews cannot overwrite an edited draft", flush=True)


def archive_path(page, base, case, width):
    name = case["id"]
    page.set_viewport_size({"width": width, "height": 870})
    visit(page, base, name)
    find = page.locator
    box = find("#methodCode")
    assert box.input_value() == case["starter"] and box.get_attribute("maxlength") == "640"
    assert find("#methodUndo").is_disabled()
    no_overflow(page)
    starter = archive(page, case, "starter")
    preview(page, name, case["starter"], starter)
    if name == "write-copy":
        changed_during_preview(page, case)
    box.fill("  #1;")
    find("#methodPreview").click()
    expect(find("#methodError")).to_contain_text("第 1 行第 3 列")
    assert not find("dialog[open]").count()
    find("#methodStarter").click()
    assert box.input_value() == case["starter"]
    find("#methodUndo").click()
    assert box.input_value() == "  #1;"
    find("#methodStarter").click()
    box.press("Control+a")
    find('[data-m-token="0"]').click()
    assert box.input_value() == case["keys"][0]
    box.press("Control+z")
    assert box.input_value() == case["starter"]
    box.fill("x"*640)
    box.press("Control+End")
    find('[data-m-token="0"]').click()
    expect(find("#methodError")).to_contain_text("640")
    assert box.input_value() == "x"*640
    code = "// 我的草稿\n"+case["solution"]
    box.fill(code)
    expect(find("#methodSaved")).to_contain_text("已保存")
    assert state(page, "methodDrafts", name) == code
    page.reload()
    find("#methodLab[data-state=ready]").wait_for()
    assert box.input_value() == code and find(".mBox").count() == 0
    solution = archive(page, case, "solution")
    preview(page, name, code, solution)
    assert box.input_value() == code
    assert find("#methodCount").inner_text() == "0 / 4"
    for key in ("methodRuns", "wrong", "predict"):
        assert not state(page, key, name)
    find(f'#methodLab a[href="#/weeks/{case["week"]}"]').click()
    find(f'.weekrefs a[href="#/methods/{name}"]').click()
    find(f'#methodLab[data-id="{name}"][data-state=ready]').wait_for()
    assert box.input_value() == code
    print(f"PASS {name} {width}px: both archives, row details, previews, undo, draft and exports", flush=True)


def stale(page, edited):
    expect(page.locator("#methodVersion")).to_contain_text("草稿已改" if edited else "与草稿一致")
    buttons = page.locator("[data-m-report]")
    assert buttons.count() == 2
    assert all(buttons.nth(i).is_disabled() == edited for i in range(2))


def live_path(page, base, case, template, workspace):
    name, week = case["id"], case["week"]
    page.set_viewport_size({"width": 360, "height": 870})
    visit(page, base, name)
    find = page.locator
    box = find("#methodCode")
    find("#methodStarter").click()
    assert box.input_value() == case["starter"]
    print("RUN XSim starter with an edit in flight and cross-page navigation", flush=True)
    with page.expect_response(base+"/api/methods", timeout=480000) as event:
        find("#methodRun").click()
        find("#methodLab[data-state=running]").wait_for()
        assert find("#methodRun").is_disabled()
        box.fill(case["solution"])
        find('#methodLinks a[href="#/methods/write-compare"]').click()
        find('#methodLab[data-id="write-compare"][data-state=ready]').wait_for()
        assert find("#methodRun").is_enabled()
        find('#methodLinks a[href="#/methods/write-copy"]').click()
        find('#methodLab[data-id="write-copy"][data-state=running]').wait_for()
        assert find("#methodRun").is_disabled()
    failed = event.value.json()
    assert event.value.ok and failed["first"] == FIRST[name], failed.get("error")
    assert event.value.request.post_data_json == {"id": name, "code": case["starter"]}
    check_result(page, failed, case["starter"])
    assert box.input_value() == case["solution"]
    stale(page, True)
    assert state(page, "wrong", name) and not state(page, "predict", name)
    assert find("#methodCount").inner_text() == "0 / 4"
    find('.nextrow a[href="#/review/wrong"]').click()
    find(f'#main a[href="#/methods/{name}"]').first.click()
    find("#methodLab[data-state=ready]").wait_for()
    stale(page, True)
    find("#methodStarter").click()
    stale(page, False)
    find("#methodUndo").click()
    stale(page, True)
    assert box.input_value() == case["solution"]
    print("PASS live starter, retained draft, stale export guard, wrong-answer review", flush=True)

    with page.expect_response(base+"/api/methods", timeout=480000) as event:
        box.press("Control+Enter")
        find("#methodLab[data-state=running]").wait_for()
    passed = event.value.json()
    assert event.value.ok and passed["first"] is None and passed["sha"] == case["version"]
    assert passed["log"] == (workspace/".runs"/(name+".log")).read_text("utf-8")
    check_result(page, passed, case["solution"])
    assert state(page, "predict", name) and not state(page, "wrong", name)
    assert find("#methodCount").inner_text() == "1 / 4"
    stale(page, False)
    archive(page, case, "starter")
    find("#methodReturn").click()
    stale(page, False)
    assert find(".mBox details pre").text_content() == case["solution"]
    box.press("Control+End")
    box.press("Space")
    stale(page, True)
    box.press("Control+z")
    stale(page, False)
    report = download(page, '[data-m-report="save"]', name+".md")
    assert all(s in report for s in (passed["simulatedAt"], passed["sha"], case["solution"], "xvlog -sv"))
    assert report.count(" | 通过 |") == passed["total"]
    for row in passed["rows"]:
        assert f"| {row['n']} | {row['ns']} | {row['input']} |" in report
    add = find('[data-m-report="attach"]')
    add.click()
    work = state(page, "works", week-1)
    assert work.startswith(template) and work.count(report) == 1
    add.click()
    assert state(page, "works", week-1) == work
    find(f'#methodLab a[href="#/weeks/{week}"]').click()
    expect(find("#work")).to_have_value(work)
    find(f'.weekrefs a[href="#/methods/{name}"]').click()
    find("#methodLab[data-state=ready]").wait_for()
    page.reload()
    find("#methodLab[data-state=ready]").wait_for()
    stale(page, False)
    assert state(page, "methodRuns", name)["sha"] == passed["sha"]
    assert find("#methodCount").inner_text() == "1 / 4"
    no_overflow(page)
    print("PASS live solution, Ctrl+Enter, work.sv, log, Markdown, duplicate guard and reload", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives-only", action="store_true", help="Skip the two slow XSim builds")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    import server
    with tempfile.TemporaryDirectory() as tmp, server.make_server(0, Path(tmp)/"history") as srv:
        workspace = Path(tmp)/"methods"
        shutil.copytree(LAB/"logs", workspace/"logs")
        shutil.copyfile(LAB/"evidence.json", workspace/"evidence.json")
        old = server.methods.HERE
        server.methods.HERE = workspace
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{srv.server_port}"
        try:
            with urlopen(base+"/api/library", timeout=15) as response:
                library = json.load(response)
            cases = library["methods"]
            assert [c["id"] for c in cases] == list(FIRST)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                page = browser.new_page()
                page.set_default_timeout(12000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                for case, width in zip(cases, (1320, 320, 360, 390)):
                    archive_path(page, base, case, width)
                assert not (workspace/".runs").exists()
                if not args.archives_only:
                    live_path(page, base, cases[0], library["weeks"][cases[0]["week"]-1]["template"], workspace)
                assert not errors, errors
                browser.close()
        finally:
            srv.shutdown()
            thread.join()
            server.methods.HERE = old
    print("PASS methods UI checks")


if __name__ == "__main__":
    main()
