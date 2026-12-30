"""Check the constraint editor in Chrome. With --live also compile on the real local XSim."""
from pathlib import Path
import argparse
import json
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server
OUT=ROOT/'output/playwright'
OUT.mkdir(parents=True,exist_ok=True)
DB={c['id']:c for c in server.constraints.catalog()}


def visit(p,route):
    p.goto(base+'#/'+route)
    p.locator(f'#main[data-route="{route}"]').wait_for()
    if route.startswith('constraints/'):
        p.locator('#csReport').wait_for()


def wide(p):
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),p.url
    assert p.locator('#constraintLab').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    assert p.locator('#csPick label').evaluate_all('els=>els.every(e=>e.offsetHeight<75 && e.scrollWidth<=e.clientWidth+1)')


def state(p):
    return p.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1'))||{}")


def snapshot(p,name):
    p.screenshot(path=OUT/(name+'.png'))


def preview(p,button='#csPreview'):
    with p.expect_response('**/api/constraints/preview') as result:
        p.locator(button).click()
    data=result.value.json()
    p.locator('#csReport[data-mode=preview]').wait_for()
    return data


def lesson_checks(p):
    visit(p,'lesson/random')
    p.locator('a[href="#/constraints/addr-set"]').first.click()
    p.locator('#csReport').wait_for()
    for q,required in [('序列',['lesson/uvm-sequence','lesson/uvm-item']),('约束',['constraints/'+k for k in DB]),
                       ('随机化失败',['lesson/uvm-rnd-guard','practice/rnd-macro'])]:
        p.locator('[data-action=search]').click()
        p.locator('#query').fill(q)
        for path in required:
            assert p.locator('#matches a[href="#/'+path+'"]').count()==1,path
        p.locator('#dialog [data-action=close]').click()
    visit(p,'practice/aligned-addr')
    p.locator('#predictCode div').first.wait_for()
    assert p.locator('#predictCode').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    p.locator('.benchTabs a[href="#/constraints"]').click()
    p.locator('#csReport').wait_for()
    assert p.locator('#constraintLab').get_attribute('data-id')=='addr-set'


def saved(p):
    for name,ns in zip(DB,[(4,16,12,0),(89,83,0,6),(21,64,43,0),(11,0,0,11)]):
        visit(p,'constraints/'+name)
        one=p.locator
        click=lambda s:one(s).click()
        assert tuple(map(int,one('#csReport .csStats').first.locator('b').all_inner_texts()))==ns
        wide(p)
        if name=='byte-range':
            click('[data-cs-cell="200"]')
            assert '末字节 15' in one('#csDetail').inner_text()
            assert '条件 2' in one('#csDetail').inner_text()
            one('[data-cs-field=addr]').select_option('13')
            assert '末字节 16' in one('#csDetail').inner_text()
            assert one('#csPages small').inner_text()=='7 / 8'
            click('#csNext')
            assert one('#csPages small').inner_text()=='8 / 8'
            click('#csPrev')
            assert one('#csPages small').inner_text()=='7 / 8'
            one('#csFilters').scroll_into_view_if_needed()
            snapshot(p,'constraint-map-'+str(p.viewport_size['width']))
        if name=='fifo-legal':
            assert one('.csCore').count()==3
            click('[data-cs-drop="1"]')
            assert one('#csStale').is_visible()
            assert one('[data-cs-drop="2"]').is_disabled()
            result=preview(p)
            assert result['allowed']==[0,1] and result['extra']==[0] and len(result['missing'])==10
            click('#csUndo')
            assert not preview(p)['allowed']
        if name=='addr-set':
            click('#csHint')
            click('.csSolution summary')
            click('#csAnswer')
            assert preview(p)['allowed']==[16,20,24,28]
            for idx,allowed in enumerate([[28],[]]):
                click(f'[data-cs-example="{idx}"]')
                assert preview(p)['allowed']==allowed
            click('#csReset')
            one('#csCode').fill('addr == ;')
            click('#csPreview')
            one('#csError:not(:empty)').wait_for()
            assert one('#csReport').count()==0
            click('#csReset')
            one('#csSeed').fill('0')
            click('#csPreview')
            assert '种子' in one('#csError').inner_text()
            click('#csReset')
        click('#csStartLog')
        one('#csReport[data-mode=starter]').wait_for()
        if name=='fifo-legal':
            assert one('.csWarn').count()==1 and one('.csRows').count()==0
        click('#csHint')
        click('.csSolution summary')
        click('#csRefLog')
        one('#csReport[data-mode=reference][data-state=exact]').wait_for()
        click('#csLoad')
        assert one('#csCode').input_value()==DB[name]['reference']
        assert not one('#csStale').is_visible()
        click('.csRows summary')
        assert one('[data-cs-draw]').count()>=16
        click('.csRows button:first-of-type')
        assert '第 1' in one('#csDetail').inner_text()
        wide(p)
        assert '实测归档' in one('#csReport').inner_text()
        for b,text in [('#csView','class request'),('#csLog','DRAW n=1')]:
            click(b)
            assert text in one('#dialog .codebody').inner_text()
            p.keyboard.press('Escape')
        for selector,marker in [('#csSource','class request'),('#csDownload','DOMAIN bits='),('#csExport','完整源码 SHA-256')]:
            with p.expect_download() as dl:click(selector)
            assert marker in dl.value.path().read_text('utf8')
        assert not state(p)['predict']
        click('#csReset')
        visit(p,'weeks/'+str(DB[name]['week']))
        assert one('a[href="#/constraints/'+name+'"]').count()>=1
    print('PASS',p.viewport_size['width'],'all four previews/archives, conflict, code, links, reports, zero credit',flush=True)


def live(p):
    visit(p,'constraints/byte-range')
    one=p.locator
    click=lambda s:one(s).click()
    def real(button,leave=False):
        with p.expect_response('**/api/constraints',timeout=200000) as job:
            click(button)
            assert one('#csRun').is_disabled()
            if leave:
                visit(p,'lesson/sv-range')
                p.locator('a[href="#/constraints/byte-range"]').first.click()
                one('#constraintLab[data-id=byte-range]').wait_for()
        r=job.value.json()
        assert job.value.ok,r.get('error')
        one('#csReport[data-mode=live]').wait_for()
        return r
    r=real('#csRun',True)
    assert not r['passed'] and state(p)['wrong']['byte-range']
    one('#csCode').fill(DB['byte-range']['reference'])
    r=real('#csRun')
    assert r['passed'] and len(r['allowed'])==89 and len(r['draws'])==16
    assert 'byte-range' not in state(p)['wrong'] and state(p)['predict']['byte-range']
    assert one('#csCount').inner_text()=='1 / 4'
    assert one('#csList .here svg').count()==1
    selected=r['after'][2]
    click(f'[data-cs-cell="{selected}"]')
    other=real('#csForce')
    assert other['supplement']==selected==other['pick'] and other['seen']==r['seen']
    assert selected not in other['after'] and r['supplement'] in other['after']
    assert one('[data-cs-filter=after]').inner_text().endswith(str(len(other['after'])))
    click('#csAttach')
    click('#csAttach')
    one('#csSeed').fill('41')
    assert one('#csStale').is_visible() and one('#csAttach').is_disabled() and one('#csForce').is_disabled()
    assert state(p)['works']['4'].count(other['sha'])==1
    p.reload()
    one('#csReport[data-mode=preview][data-state=exact]').wait_for()
    assert one('#csSeed').input_value()=='41'
    assert one('#csCode').input_value()==DB['byte-range']['reference']
    assert one('#csCount').inner_text()=='1 / 4'
    visit(p,'weeks/5')
    assert other['sha'] in one('textarea').first.input_value()
    click('[data-action=storage]')
    with p.expect_download() as dl:click('[data-action=export]')
    other_page=p.context.browser.new_page()
    visit(other_page,'home')
    other_page.locator('[data-action=storage]').click()
    other_page.locator('#restore').set_input_files(dict(name='backup.json',mimeType='application/json',buffer=dl.value.path().read_bytes()))
    other_page.wait_for_function("JSON.parse(localStorage.getItem('ic-academy.v1')||'{}').ruleDrafts?.['byte-range']?.seed===41")
    assert state(other_page)['works']['4']==state(p)['works']['4']
    other_page.close()
    print('PASS three real XSim runs, wrong/retry, leave during run, targeted replay, stale state, weekly evidence, backup and restore',flush=True)


def check(use_live):
    with sync_playwright() as playwright:
        b=playwright.chromium.launch(channel='chrome')
        for width in [320,390,1360]:
            p=b.new_page(viewport={'width':width,'height':905})
            p.set_default_timeout(6000)
            errors=[]
            p.on('pageerror',lambda err:errors.append(err.stack))
            if width!=1360:lesson_checks(p)
            if width==390:p.locator('[data-action=theme]').click()
            saved(p)
            if use_live and width==1360:live(p)
            assert not errors,errors
            p.close()
        b.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--live',action='store_true')
    with tempfile.TemporaryDirectory() as history:
        srv=server.make_server(0,Path(history))
        base=f'http://127.0.0.1:{srv.server_port}/'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:check(ap.parse_args().live)
        finally:srv.shutdown();srv.server_close()
