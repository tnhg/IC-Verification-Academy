"""Exercise project-specific teaching tickets on real ephemeral HTTP and Chrome.

Run with python tests/tickets_ui.py. Uses fresh browser contexts and no saved
learner data. Only Playwright responses are corrupted, never the archives.
"""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading

from playwright.async_api import async_playwright, expect

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import server

FIDS = dict(expect="#ticketExpect", actual="#ticketActual", close="#ticketClose")
STORAGE = "ic-academy.v1"


async def state(page):
    return await page.evaluate("key=>JSON.parse(localStorage.getItem(key)||'{}')", STORAGE)


async def visit(page, base, name, mode):
    await page.goto(base+"#/debug/"+name)
    await page.locator(f'#main[data-route="debug/{name}"] #ticketLab[data-project="{name}"][data-state="{mode}"]').wait_for()


async def fits(page, name):
    metrics = await page.evaluate("""()=>{
      const e=document.querySelector('#ticketLab')
      return [innerWidth,document.body.scrollWidth,e.clientWidth,e.scrollWidth]
    }""")
    width, full, client, scroll = metrics
    assert full <= width+1 and scroll <= client+1, (name, metrics)


def source(project, fault, files, anchors):
    """Independent oracle. Read actual files by their registered keys."""
    name = project["id"]
    meta = anchors[name]
    assert meta["commit"] == project["commit"]
    answer = fault["lines"][fault["answer"]]
    expected = {}
    sizes = {"router2": (2,3), "power": (2,2), "rle": (1,2), "uvm-bridge": (1,2)}.get(name,(1,1))
    for i,(group,key) in enumerate((("normal",project["logKey"]),("fault",fault["key"]))):
        path = files[key]
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        assert digest == meta[group+"SHA"]
        begin = meta[group]
        lines = raw.decode("utf-8-sig").splitlines()[begin-1:begin-1+sizes[i]]
        assert len(lines) == sizes[i]
        expected[group] = (path.relative_to(ROOT).as_posix(),digest,begin,lines)
    assert answer in expected["fault"][3][0]
    return expected


async def check_case(page, base, width, project, fault, refs, meta, paths):
    name = project["id"]
    q = page.locator
    await visit(page,base,name,"locked")
    assert not any(u.endswith("/api/tickets/"+name) for u in paths)
    assert await q("#ticketLab textarea, #ticketPreview, #ticketDownload, [data-ticket-source]").count()==0
    answer = fault["answer"]
    await q(f'[data-action="evidence:{(answer+1)%len(fault["lines"])}"]').click()
    await expect(q("#ticketLab")).to_have_attribute("data-state","locked")
    assert not any(u.endswith("/api/tickets/"+name) for u in paths)
    notes = f"{name} 首处异常 {width}\n# 保留原文标记\n<code> & ${{value}}"
    await q("#diagnosis").fill(notes)
    await q(f'[data-action="evidence:{answer}"]').click()
    await q('#ticketLab[data-state="ready"]').wait_for()
    assert any(u.endswith("/api/tickets/"+name) for u in paths)
    assert await q("#diagnosis").input_value() == notes
    assert await q("#ticketLab mark").text_content() == fault["lines"][answer]
    assert await q("#ticketLab mark").count()==1
    for group, (path,digest,begin,rows) in refs.items():
        box = q(f'[data-ticket-source="{group}"]')
        assert path in await box.inner_text()
        actual = await box.locator("[data-line]").evaluate_all(
            "els=>els.map(e=>[Number(e.dataset.line),e.querySelector('code').textContent])")
        assert actual == [[begin+i,s] for i,s in enumerate(rows)], (width,name,group,actual)
    scope = await q("#ticketScope").inner_text()
    assert meta["tip"] in scope and ("仅有汇总" in scope) == (meta["kind"]=="汇总")
    await q("#ticketDetails summary").click()
    cmd = project["command"]
    fault_cmd = "python labs/rtl/mutation.py" if name=="uart" else cmd+" --fault"
    assert (await q("#ticketDetails code").all_text_contents()) == [project["commit"],cmd+"\n"+fault_cmd]
    await fits(page,name)
    draft = {k:f"{name} {k} {width} 中文 <b> & 'one'\n第二行" for k in FIDS}
    for k,selector in FIDS.items():
        assert await q(selector).get_attribute("maxlength")=="1200"
        assert await q(selector).input_value()==""
        await q(selector).fill(draft[k])
    notes+="\n```\n# 补充判断\n```"
    await q("#ticketEditAnalysis").click()
    await expect(q("#diagnosis")).to_be_focused()
    await q("#diagnosis").fill(notes)
    saved = await state(page)
    assert saved["ticketDrafts"][name]==draft and saved["analysis"][name]==notes
    await q("#ticketPreview").click()
    await expect(q("#ticketMarkdown")).to_be_visible()
    assert await q("#ticketMarkdown *").count()==0
    preview = await q("#ticketMarkdown").text_content()
    await page.keyboard.press("Escape")
    async with page.expect_download() as pending:
        await q("#ticketDownload").click()
    dl = await pending.value
    assert dl.suggested_filename==name+"-ticket.md"
    md = (await dl.path()).read_text(encoding="utf8")
    assert md==preview, (name,"preview and file disagree")
    assert md.startswith("# [教学注错] "+project["title"]) and "复跑 ALU 并提交一份缺陷单" not in md
    assert all(s in md for s in [fault["title"],project["commit"],cmd,fault_cmd,notes,meta["tip"],
               "平台归档复盘","待复测，未关闭","复测与关闭标准",*draft.values()])
    for path,digest,begin,rows in refs.values():
        assert path in md and digest in md
        for i,s in enumerate(rows):
            assert f"{begin+i}  {s}" in md
    assert ("仅有汇总" in md)==(meta["kind"]=="汇总")
    if name=="router2":
        await q("#ticketAppend").click()
        first = (await state(page))["works"]["6"]
        assert notes in first and "HOLD_BROKEN" in first and "其他项目的文字" in first
        await q("#ticketAppend").click()
        assert (await state(page))["works"]["6"]==first
        await expect(q("#ticketStatus")).to_contain_text("相同内容")
        await q('#ticketLab a[href="#/weeks/7"]').click()
        await expect(q("#work")).to_have_value(first)
        await visit(page,base,name,"ready")
        await page.reload()
        await q('#ticketLab[data-state="ready"]').wait_for()
        assert await q("#diagnosis").input_value()==notes
        for key,selector in FIDS.items():
            assert await q(selector).input_value()==draft[key]
        await q("#ticketAppend").click()
        assert (await state(page))["works"]["6"]==first
        await q("#ticketActual").fill("更正后的现场")
        await q("#ticketAppend").click()
        more = (await state(page))["works"]["6"]
        assert more.startswith(first) and "更正后的现场" in more
        await q('#ticketLab a[href="#/weeks/7"]').click()
        damaged = more + "\n~~~text\n手写摘录，暂未封口"
        await q('#work').fill(damaged)
        await visit(page,base,name,"ready")
        await q('#ticketActual').fill("第三版现场")
        await q('#ticketAppend').click()
        await expect(q('#ticketStatus')).to_contain_text("未闭合")
        assert (await state(page))["works"]["6"]==damaged
        await q('#ticketLab a[href="#/weeks/7"]').click()
        await q('#work').fill(damaged+"\n~~~")
        await visit(page,base,name,"ready")
        await q('#ticketAppend').click()
        await expect(q('#ticketSync')).to_contain_text("第 3 版")
        assert (await state(page))["works"]["6"].startswith(damaged+"\n~~~")
    await fits(page,name)


async def check_width(browser, base, width, pairs, errors):
    page = await browser.new_page(viewport={"width":width,"height":900},accept_downloads=True)
    page.set_default_timeout(14000)
    page.on("pageerror",lambda exc:errors.append((width,str(exc))))
    paths=[]
    page.on("request",lambda request:paths.append(request.url))
    try:
        await page.goto(base+"#/weeks/7")
        await page.locator("#work").fill("其他项目的文字")
        for p,f,refs,meta in pairs:
            try:
                await check_case(page,base,width,p,f,refs,meta,paths)
            except Exception as exc:
                raise AssertionError(f"{width} px {p['id']}: {exc}") from exc
        current=await state(page)
        assert len(current["ticketDrafts"]) == len(pairs)
        assert not current["checks"], "Drafts must not auto-sign the assignment"
        assert not any("/api/run" in x for x in paths)
        print(f"PASS {width} px, {len(pairs)} project tickets, draft isolation, exact previews and Markdown files, week 7 deduplication",flush=True)
    finally:
        await page.close()


async def reject_damage(browser,base,project,f,mode,errors):
    page=await browser.new_page(viewport={"width":320,"height":840})
    page.set_default_timeout(12000)
    page.on("pageerror",lambda exc:errors.append((mode,str(exc))))
    name=project["id"]
    touched=[]
    async def intercept(route):
        resp=await route.fetch()
        data=await resp.json()
        if mode=="commit":data["commit"]="0"*40
        elif mode=="project":data["id"]="different"
        elif mode=="faultLine":data["fault"]["line"]+=1
        elif mode=="normalText":data["normal"]["lines"][0]+=" modified"
        elif mode=="faultShort":data["fault"]["lines"].pop()
        elif mode=="faultPath":data["fault"]["path"]="wrong.log"
        elif mode=="sha":data["normal"]["sha"]="f"*64
        elif mode=="command":data["faultCommand"]="another"
        elif mode=="log":data["text"]+="changed archive\n"
        else:raise AssertionError(mode)
        touched.append(mode)
        await route.fulfill(response=resp,json=data)
    endpoint="/api/text/"+project["logKey"] if mode=="log" else "/api/tickets/"+name
    await page.route("**"+endpoint,intercept)
    try:
        await visit(page,base,name,"locked")
        await page.locator(f'[data-action="evidence:{f["answer"]}"]').click()
        await page.locator('#ticketLab[data-state="error"] [role=alert]').wait_for()
        assert touched and await page.locator('#ticketDownload,#ticketAppend,#ticketPreview').count()==0
        await fits(page,name)
    finally:
        await page.close()


async def main():
    lib,files=server.library()
    projects={p["id"]:p for p in lib["projects"] if p["canInject"]}
    faults={f["project"]:f for f in lib["faults"]}
    anchors=json.loads((ROOT/"content/tickets.json").read_bytes())
    assert set(anchors)==set(projects)==set(faults)
    pairs=[(projects[k],f,source(projects[k],f,files,anchors),anchors[k]) for k,f in faults.items()]
    errors=[]
    with tempfile.TemporaryDirectory() as tmp:
        srv=server.make_server(0,Path(tmp))
        t=threading.Thread(target=srv.serve_forever,daemon=True)
        t.start()
        base=f"http://127.0.0.1:{srv.server_port}/"
        try:
            async with async_playwright() as pw:
                browser=await pw.chromium.launch(channel="chrome")
                results=await asyncio.gather(*(check_width(browser,base,w,pairs,errors)
                                               for w in (320,390,1360)),return_exceptions=True)
                for result in results:
                    if isinstance(result,BaseException):raise result
                modes=("commit","project","faultLine","normalText","faultShort","faultPath","sha","command","log")
                for mode in modes:
                    await reject_damage(browser,base,projects["router2"],faults["router2"],mode,errors)
                assert not errors,errors
                print(f"PASS {len(modes)} mismatched or damaged responses rejected",flush=True)
                await browser.close()
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=5)


if __name__=="__main__":
    asyncio.run(main())
