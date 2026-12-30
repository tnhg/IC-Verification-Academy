"""Student path from a counterexample to an exported, checked SV expression."""
from pathlib import Path
from urllib.request import urlopen
import json
from playwright.sync_api import sync_playwright

ORIGIN='http://127.0.0.1:38180/'
db=json.load(urlopen(ORIGIN+'api/library'))
folder=Path(__file__).resolve().parents[1]/'output/playwright'
folder.mkdir(parents=True,exist_ok=True)


def visit(page, route):
    page.goto(ORIGIN+'#/'+route)
    page.locator('#main[data-route="'+route+'"] h1').first.wait_for()
    if route.startswith('workshop/'):
        page.wait_for_function("() => !!document.querySelector('#judge')?.onclick")


def no_overflow(page):
    assert page.locator('body').evaluate('b=>b.scrollWidth<=b.clientWidth+1')


with sync_playwright() as p:
    browser=p.chromium.launch(channel='chrome')
    page=browser.new_page(viewport={'width':1320,'height':900})
    page.set_default_timeout(14000)
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    find=page.locator
    for i,c in enumerate(db['workshop']):
        w=(1320,390,360,320,390,1280)[i]
        page.set_viewport_size({'width':w,'height':870})
        name=c['id']
        visit(page,'workshop/'+name)
        assert find('#expr').input_value()==c['starter']
        no_overflow(page)
        if i==2:
            find('[data-action=theme]').click()
        if name=='div-check':
            for key in ('*','+',"'","8'd0"):
                assert find('[data-insert="'+key+'"]').count()==1
        if i==0:
            find('#expr').fill('valid = ready')
            find('#judge').click()
            find('#judgeError .feedback').wait_for()
            assert '赋值' in find('#judgeError').inner_text()
            find('#restoreExpr').click()
        find('#judge').click()
        find('.judgeReceipt.miss').wait_for()
        assert c['starter']==find('#testedExpr').inner_text()
        no_overflow(page)
        if name=='strict':
            assert "2'b0X" in find('#counterExample').inner_text()
            assert "1'bX" in find('#counterExample').inner_text()
        if name=='div-check':
            assert '8 × 2 + 0 = 16' in find('#counterExample').inner_text()
        if name in ('div-check','strict','fire'):
            find('.judgeReceipt').screenshot(path=folder/f'judge-{name}.png')
        if find('[data-miss="1"]').count():
            find('[data-miss="1"]').click()
            assert find('[data-miss="1"]').get_attribute('aria-pressed')=='true'
        find('#expr').press('End')
        key=next(iter(c['signals']))
        find('[data-insert="'+key+'"]').click()
        assert find('#expr').input_value()==c['starter']+key
        assert '等待验证' in find('#judgeVersion').inner_text()
        assert c['starter']==find('#testedExpr').inner_text()
        find('#expr').press('Control+z')
        assert find('#expr').input_value()==c['starter']
        visit(page,'review/wrong')
        find('a[href="#/workshop/'+name+'"]').first.click()
        find('.judgeReceipt.miss').wait_for()
        assert c['starter']==find('#testedExpr').inner_text()
        find('#expr').fill(c['solution'])
        find('#restoreExpr').click()
        find('#undoExpr').click()
        assert find('#expr').input_value()==c['solution']
        find('#expr').press('Control+Enter')
        find('.judgeReceipt.success').wait_for()
        assert find('#testedExpr').inner_text()==c['solution']
        find('#showTB').click()
        assert 'endmodule' in find('dialog').inner_text()
        page.keyboard.press('Escape')
        with page.expect_download() as event:
            find('#exportTB').click()
        dest=folder/(name+'.sv')
        event.value.save_as(dest)
        assert 'module workshop;' in dest.read_text('ascii')
        assert dest.read_text('ascii')==page.evaluate("(id)=>JSON.parse(localStorage.getItem('ic-academy.v1')).judged[id].r.source",name)
        page.reload()
        find('.judgeReceipt.success').wait_for()
        assert find('#expr').input_value()==c['solution']
        assert f'{i+1} / 6' in find('#judgeCount').inner_text()
        no_overflow(page)
        visit(page,'review/wrong')
        assert find('.empty').count()==1
        print('PASS',name,w,'starter, undo, reattempt, persistent evidence, solution, download',flush=True)
    page.set_viewport_size({'width':1320,'height':900})
    find('[data-action=storage]').click()
    with page.expect_download() as event:
        find('[data-action=export]').click()
    backup=event.value.path()
    data=json.loads(backup.read_text('utf8'))['data']
    assert 'judged' not in data and 'batches' not in data and len(data['drafts'])==6
    other=browser.new_page(viewport={'width':1320,'height':900})
    visit(other,'workshop/fire')
    other.locator('#expr').fill('ready')
    other.locator('[data-action=storage]').click()
    other.locator('#restore').set_input_files(backup)
    other.get_by_text('已合并学习记录').wait_for()
    assert other.locator('#expr').input_value()=='ready'
    visit(other,'workshop/strict')
    assert other.locator('#expr').input_value()=='observed === expected'
    assert '6 / 6' in other.locator('#judgeCount').inner_text() and other.locator('.judgeReceipt').count()==0
    print('PASS backup restores progress, merges drafts and excludes simulation output')
    assert not errors,errors
    browser.close()
print('PASS all workshop UI checks')
