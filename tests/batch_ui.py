"""Live local simulator test. Uses a disposable browser profile and leaves real reports."""
from pathlib import Path
from playwright.sync_api import sync_playwright

base='http://127.0.0.1:38180/#/runs'
out=Path(__file__).resolve().parents[1]/'output/playwright'
out.mkdir(exist_ok=True,parents=True)

def go(path=''):
    page.goto(base+path)
    page.locator('#runArea').wait_for()


def trial():
    page.locator('[data-action^="batchStart:"]').click()
    page.locator('.receipt').wait_for()
    page.reload()
    page.locator('.receipt').wait_for()
    page.locator('[data-action="batchDownload"]').wait_for(timeout=300000)
    report=page.locator('.receipt')
    print(report.locator('h2').inner_text(),report.locator('.runMiniSummary').inner_text(),flush=True)
    assert report.locator('.b-complete').count()==1,report.inner_text()
    assert not report.locator('.b-failed').count()


with sync_playwright() as p:
    browser=p.chromium.launch(channel='chrome')
    page=browser.new_page(viewport={'width':1420,'height':960})
    page.set_default_timeout(8000)
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    go('/closure')
    assert page.locator('#coverageTotal').inner_text()=='8 / 12'
    page.locator('[data-cover="close-w0"]').check()
    assert page.locator('#coverageTotal').inner_text()=='8 / 12'
    page.locator('[data-cover="close-w0"]').uncheck()
    for n,name in enumerate(['close-r0','close-r8','close-w3','close-w4']):
        page.locator(f'[data-cover="{name}"]').check()
        assert page.locator('#coverageTotal').inner_text()==f'{9+n} / 12'
    page.screenshot(path=out/'coverage-plan.png')
    trial()
    assert page.locator('#coverageTotal').inner_text()=='12 / 12'
    assert page.locator('.reportRow .b-passed').count()==5
    page.locator('[data-action="batchLog:0"]').click()
    assert '第 34 笔' in page.locator('dialog').inner_text()
    page.keyboard.press('Escape')
    with page.expect_download() as save:
        page.locator('[data-action="batchDownload"]').click()
    save.value.save_as(out/'local-coverage.md')
    md=(out/'local-coverage.md').read_text('utf-8')
    assert md.count(' write=')>=38 and '实测覆盖 12/12' in md
    assert '6  8  5\n1  1  1\n4  5  4\n1  1  1' in md
    print('PASS 34 real baseline transactions + 4 distinct additions, 12/12 cross, reload and report',flush=True)
    page.screenshot(path=out/'coverage-measured.png',full_page=True)
    go()
    page.locator('[data-action="batchPreset:clear"]').click()
    for name in ('ram','rv32i'):
        for suffix in ('','!'):
            page.locator(f'[data-job="{name}{suffix}"]').check()
    trial()
    assert page.locator('.reportRow .b-passed').count()==2
    assert page.locator('.reportRow .b-detected').count()==2
    page.screenshot(path=out/'local-regression.png')
    for name in ('ram','rv32i'):
        page.goto(base.removesuffix('runs')+'project/'+name)
        assert '本机重跑成功' in page.locator('#gate .pass').inner_text()
        assert '通关条件' in page.locator('#gate').inner_text()
    go('/history')
    page.locator('.runRecord').first.wait_for()
    assert page.locator('.runRecord').count()>=2
    assert not errors,errors
    browser.close()
print('PASS RAM and RV32I regression plus both mutations, no quiz bypass, history restored')
