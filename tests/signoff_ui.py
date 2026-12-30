"""Exercise student grading and the optional live XSim API with a disposable profile."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

base='http://127.0.0.1:38180/#/'
folder=Path(__file__).resolve().parents[1]/'output/playwright'
folder.mkdir(exist_ok=True,parents=True)
scenarios=[('fatal',5),('accept',8),('missing',7),('gap',8),('diff',7),('duplicate',6)]
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome')
    a=b.new_page(viewport={'width':390,'height':844})
    a.set_default_timeout(7000)
    errors=[]
    a.on('pageerror',lambda e:errors.append(str(e)))
    loc=a.locator
    def open_lab():
        a.goto(base+'runs/signoff')
        loc('#signoff[data-state=ready]').wait_for()

    a.goto(base+'weeks/12')
    loc('#work').fill('自己的笔记 · 保留')
    open_lab()
    for width in [320,360,390,1366]:
        a.set_viewport_size(dict(width=width,height=930))
        assert loc('body').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2'),width
        assert len(loc('.sgRows button').all())==5
        loc('[data-sg-id="5"]').click()
        assert 'UVM_FATAL' in loc('.sgEvidence').inner_text()
        assert loc('body').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2'),width
        loc('#sgReason').select_option('accept')
        loc('#sgSubmit').click()
        loc('#sgFeedback .bad').wait_for()
        a.screenshot(path=folder/f'signoff-{width}.png')
    print('PASS signoff at 320/360/390/1366, rejected incorrect acceptance',flush=True)
    for i,(reason,tag) in enumerate(scenarios,1):
        loc(f'[data-sg-case="{i}"]').click()
        loc('#sgReason').select_option(reason)
        loc('#sgSubmit').click()
        assert '结论对了' in loc('#sgFeedback .bad').inner_text()
        loc(f'[data-sg-id="{tag}"]').click()
        loc('#sgSubmit').click()
        loc('#sgFeedback .right').wait_for()
        assert f'第 {tag} 笔' in loc('#sgFeedback .right').inner_text()
        assert f'{i} / 6' in loc('#signoff .pass').inner_text()
    loc('#sgLog').click()
    with a.expect_download() as raw:
        loc('#sgSaveLog').click()
    log=raw.value.path().read_text(encoding='utf8')
    assert 'COMPARE index=7 id=6' in log and 'COMPARE index=8 id=8' in log
    a.keyboard.press('Escape')
    loc('#sgSource').click()
    assert 'compare_one' in loc('#dialog .codebody').inner_text()
    a.keyboard.press('Escape')
    with a.expect_download() as out:
        loc('#sgDownload').click()
    report=out.value.path().read_text(encoding='utf8')
    assert report.count('### 案例')==6 and report.count('XSim 退出码 0')==6
    loc('#sgAdd').click()
    loc('#sgAdd').click()
    loc('#signoff a[href="#/weeks/12"]').click()
    value=loc('#work').input_value()
    assert value.startswith('自己的笔记 · 保留') and value.count('### 案例')==6
    a.reload()
    open_lab()
    assert '6 / 6' in loc('#signoff .pass').inner_text()
    print('PASS six verdicts, 6 rejected wrong IDs, log, code, report, week notes, reload',flush=True)
    a.route('**/api/signoff',lambda route:route.fulfill(status=409,json=dict(error='模拟占用')))
    loc('#sgRun').click()
    loc('#sgNotice').get_by_text('模拟占用',exact=False).wait_for()
    assert '归档实测' in loc('#sgNotice').inner_text()
    a.unroute('**/api/signoff')
    print('PASS busy server retains archive',flush=True)
    if '--live' in sys.argv:
        with a.expect_response(lambda r:r.url.endswith('/api/signoff') and r.request.method=='POST',timeout=420000) as result:
            loc('#sgRun').click()
            assert loc('#sgRun').is_disabled()
            a.goto(base+'lesson/uvm-check-tail')
            loc('#quiz').wait_for()
            open_lab()
        assert result.value.ok, result.value.text()[:500]
        loc('#sgNotice').get_by_text('六组日志均符合',exact=False).wait_for()
        assert '本次复跑' in loc('#signoff').inner_text()
        assert len(result.value.json()['runs'])==6
        print('PASS six live XSim runs and cross-page navigation',flush=True)
    assert not errors,errors
    b.close()
