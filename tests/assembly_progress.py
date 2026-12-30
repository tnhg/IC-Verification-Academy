"""Verify the archive, import, rerun and daily calendar retain separate meanings."""
import argparse
from pathlib import Path
import json
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server


def check(browser,base,live):
    ctx=browser.new_context(viewport={"width":1200,"height":860})
    page=ctx.new_page()
    errs=[]
    page.on("pageerror",lambda error:errs.append(error))
    q=page.locator
    page.goto(base+"#/assemble/3/study-task.assemble-3")
    q("#assembly[data-state=ready]").wait_for()
    stage=q('#studyDock[data-key="task.assemble-3"]')
    state=lambda:page.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1'))")
    def restore(a):
        q('[data-action="storage"]').first.click()
        pkg=dict(version=1,data=dict(done={},notes={},assembly=a))
        q("#restore").set_input_files({"name":"assembly.json","mimeType":"application/json",
                                       "buffer":json.dumps(pkg).encode()})
        q("#assembly[data-state=ready]").wait_for()
        q('dialog[open]').wait_for(state="hidden")
    def pick(j,v):
        q(f'[data-pick="{j}-{v}"]').click()
    pick(0,0)
    pick(1,1)
    q("#asCheck").click()
    current=state()["assembly"]
    assert not current["passed"] and current["checked"]["2"]
    bad=dict(answers={"0":[-1,8],"2":[1,0]},passed={"0":[1,0],"1":[0,0],"fake":[1,0]},
             checked={"0":True},verified={"early":"PASS"},version="stale")
    restore(bad)
    assert state()["assembly"]==current
    bad["version"]=current["version"]
    restore(bad)
    s=state()["assembly"]
    assert s["passed"]=={"0":[1,0]} and s["answers"]["2"]==[0,1] and "verified" not in s
    assert "0" not in s["checked"] and s["answers"]["0"]==[None,None]
    expect(q("#asCount")).to_contain_text("实跑 0 / 4")
    page.goto(base+"#/study")
    q('#studyStart button.primary').click()
    page.wait_for_function("JSON.parse(localStorage.getItem('ic-academy.v1')).study.prefs !== null")
    page.goto(base+"#/assemble/3/study-task.assemble-3")
    q("#assembly[data-state=ready]").wait_for()
    expect(stage).to_be_visible()
    expect(stage).not_to_contain_text("此步已完成")
    pick(0,1)
    pick(1,0)
    q("#asCheck").click()
    expect(stage).to_contain_text("此步已完成")
    assert state()["assembly"]["passed"]=={"0":[1,0],"2":[1,0]}
    assert not state()["ran"]
    print("PASS assembly progress, version and local draft priority, imported claims, daily completion",flush=True)
    if live:
        q("#asRun").click()
        expect(q("#asReceipt")).to_contain_text("本机已复核",timeout=320000)
        expect(q("#asReceipt")).to_contain_text("DETECTED early READ_MISMATCH RESULT case=early")
        expect(q("#asCount")).to_contain_text("实跑 1 / 4")
        with page.expect_download() as result:
            q("#asDownload").click()
        out=Path(result.value.path()).read_text("utf8")
        assert out.count("本页本机重跑已核对")==1 and out.count("课程归档")==1
        assert not state()["ran"]
        page.reload()
        expect(q("#asCount")).to_contain_text("实跑 0 / 4")
        print("PASS browser ran real XSim early, exact events, download distinguishes archive, reload clears receipt",flush=True)
    sample=(ROOT/"labs/firstuvm/logs/early.log").read_text("utf8").splitlines()
    observed=[s for s in sample if s.startswith(("LAB_","RESULT "))]
    receipt="DETECTED early READ_MISMATCH "+observed[-1]
    page.route("**/api/run",lambda r:r.fulfill(json={"output":"\n".join(observed[1:]+[receipt])}))
    q("#asRun").evaluate("node=>node.disabled=false")
    q("#asRun").click()
    expect(q("#asReceipt")).to_contain_text("实跑与归档事件不一致")
    expect(q("#asCount")).to_contain_text("实跑 0 / 4")
    assert not errs,errs
    ctx.close()
    print("PASS missing event rejected with correct final verdict")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as temp,server.make_server(0,Path(temp)/"batches") as srv:
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel="chrome")
                check(browser,f"http://127.0.0.1:{srv.server_port}/",args.live)
                browser.close()
        finally:
            srv.shutdown()
            thread.join(timeout=5)
