"""First-day walkthrough on an isolated server. Includes a real traffic rerun."""
import json
from pathlib import Path
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server


def test(page,width):
    def stage(n):
        expect(q('#firstLab[data-state=ready]')).to_have_attribute('data-stage',str(n))
        assert page.evaluate('document.body.scrollWidth <= innerWidth + 1')
        assert q('#firstLab').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
    def click(action,n=''):
        q(f'[data-fc="{action}"]'+(f'[data-value="{n}"]' if n!='' else '')).click()
    def visit(name):
        page.goto(base+'#/'+name)
        q('#main[data-route="'+('/'.join(name.split('/')[:2]))+'"]').wait_for()
    q=page.locator
    page.set_default_timeout(6500)
    visit('home')
    assert q('.hero .primary').get_attribute('href')=='#/lesson/edge'
    q('.hero .primary').click()
    q('[data-action="edgeFlip:0"]').click()
    expect(q('.fcNudge')).to_contain_text('还改了')
    q('[data-action=edgeReset]').click()
    q('[data-action="edgeFlip:2"]').click()
    expect(q('.fcNudge.done')).to_contain_text('已改对')
    q('[data-action="answer:1"]').click()
    q('#quiz a[href="#/first"]').click()
    stage(0)
    click('next')
    expect(q('#fcHint')).to_contain_text('分别')
    click('ns','010')
    click('ew','100')
    click('next')
    stage(0)
    expect(q('#fcHint')).to_contain_text('南北')
    click('ns','100')
    click('next')
    stage(1)
    click('obs',6)
    click('next')
    expect(q('#fcHint')).to_contain_text('第 6 步')
    visit('home')
    q('.hero a[href="#/first"]').click()
    stage(1)
    click('obs',7)
    expect(q('.fcLog')).to_contain_text('STEP 7 ns=77 expected=100/100 got=100/001')
    click('next')
    stage(2)
    click('next')
    expect(q('#fcHint')).to_contain_text('东西提前绿')
    mask=1
    for i in [0,1,3,2,4,5,7,6]:
        for n in range(3):
            if (i^mask)&(1<<n):click('toggle',n)
        mask=i
        assert q('.fcMatrix .fcMiss').count()==[3,2,1,1,1,1,0,0][i]
        q('.fcMain summary').click()
        assert q('.fcLog code').count()==4 and q('.fcLog').inner_text().count(f'rules={i:03b}')==4
        q('.fcMain summary').click()
    click('next')
    stage(3)
    q('#firstNote').fill('反方向呢？<button>test</button>')
    page.reload()
    stage(3)
    assert '反方向呢' in q('#firstNote').input_value()
    with page.expect_download() as dl: click('export')
    out=dl.value.path().read_text(encoding='utf8')
    assert 'rules=110' in out and 'STEP 7 ns=77' in out and '第 35 行' in out and '反方向呢' in out
    visit('project/traffic/replay')
    expect(q('#trafficLab')).to_have_attribute('data-step','7')
    q('[data-action=trafficSeek]').click()
    expect(q('#trafficLab')).to_have_attribute('data-step','6')
    visit('debug/traffic')
    q('[data-action="evidence:3"]').click()
    expect(q('#finding .bad')).to_contain_text('同一处错误')
    expect(q('#finding .bad')).to_be_in_viewport()
    assert q('.evidence b').last.evaluate('b=>b.clientHeight<30')
    visit('home')
    q('.hero a[href="#/project/traffic/quiz"]').click()
    expect(q('[data-action="answer:0"]')).to_be_in_viewport()
    q('[data-action="answer:2"]').click()
    visit('home')
    q('.hero a[href="#/project/traffic/run"]').click()
    expect(q('[data-action=run]')).to_be_focused()
    assert q('#runStatus').inner_text()==''
    assert '实战已通关' not in q('#gate').inner_text()
    if width==390:
        q('[data-action=run]').click()
        expect(q('#runStatus')).to_contain_text('本次重跑通过',timeout=60000)
        expect(q('#gate')).to_contain_text('实战已通关')
        q('#runStatus a[href="#/project/traffic/replay"]').click()
        expect(q('#trafficLab')).to_have_attribute('data-step','7')
        print('PASS real traffic project rerun after worksheet and quiz')
    if width==1440:
        q('[data-action=storage]').click()
        with page.expect_download() as dl:q('[data-action=export]').click()
        saved=dl.value.path()
        assert json.loads(saved.read_bytes())['data']['first']['solved']==6
        page.evaluate('localStorage.clear()')
        page.reload()
        q('[data-action=storage]').click()
        q('#restore').set_input_files(saved)
        expect(q('#toast')).to_have_text('已合并学习记录')
        visit('first')
        stage(3)
        assert '反方向呢' in q('#firstNote').input_value()
        print('PASS backup and merge')
    print('PASS first-day route, bad choices, resume, 8 rule masks, export and gate at',width,flush=True)


with tempfile.TemporaryDirectory() as tmp:
    srv=server.make_server(0,Path(tmp))
    base=f'http://127.0.0.1:{srv.server_port}/'
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    errors=[]
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome')
            for w in (320,390,1440):
                a=browser.new_page(viewport=dict(width=w,height=830))
                a.on('pageerror',lambda err:errors.append(str(err)))
                test(a,w)
                a.close()
            a=browser.new_page()
            d=server.library()[0]
            key=next(f['key'] for proj in d['projects'] if proj['id']=='traffic' for f in proj['files'] if f['path']=='logs/first_check.log')
            def corrupt(route):
                result=route.fetch()
                obj=result.json()
                obj['text']=obj['text'].replace('alarm=0','alarm=1',1)
                route.fulfill(response=result,json=obj)
            a.route('**/api/text/'+key,corrupt)
            a.goto(base+'#/first')
            expect(a.locator('#firstLab')).to_have_attribute('data-state','error')
            assert not errors,errors
            print('PASS altered checker result rejected')
            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()
