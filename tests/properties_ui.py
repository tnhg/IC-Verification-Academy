"""Exercise the single-step property editor on Chrome and, with --live, real XSim."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server

OUT=ROOT/'output/playwright'
OUT.mkdir(parents=True,exist_ok=True)
library=server.library()[0]
DB={c['id']:c for c in library['properties']}
answer=next(f['answer'] for f in library['faults'] if f['project']=='router2')


def state(p):
    return p.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1'))||{}")


def visit(p,route):
    p.goto(base+'#/'+route)
    p.locator(f'#main[data-route="{route}"]').wait_for()
    if route.startswith('properties/'):
        p.locator('#prReport').wait_for()


def fit(p):
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),p.url
    assert p.locator('#propertyLab').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),p.url
    assert p.locator('#prSample table').evaluate('e=>e.offsetWidth<=e.parentElement.clientWidth'),p.url


def check_archive(p,width):
    one=p.locator
    click=lambda s:one(s).click()
    for name,size,diff in zip(DB,[8,64,256,32],[2,2,32,8]):
        c=DB[name]
        visit(p,'lesson/'+c['lesson'])
        with p.expect_response('**/api/properties/preview') as req:
            one(f'a[href="#/properties/{name}"]').first.click()
        one('#prReport[data-mode=preview][data-state=different]').wait_for()
        r=req.value.json()
        assert (r['matrix']['size'],r['matrix']['different'])==(size,diff)
        fields=list(c['flags'])+list(c['history'])
        assert one('#prSample tbody th').all_inner_texts()==fields
        fit(p)
        code=one('#prCode')
        click('#prTry')
        assert code.input_value()==c['example'][1] and one('#prStale').is_visible()
        click('#prUndo')
        assert code.input_value()==c['starter'] and one('#prStale').is_hidden()
        click('#prSyntax')
        if name=='idle-count':assert '$stable(samples)' in one('#dialog').inner_text()
        p.keyboard.press('Escape')
        click('#prStarter')
        one('#prReport[data-mode=starter]').wait_for()
        click('#prProof summary')
        assert 'tick=' in one('#prProof pre').inner_text() or 'PINS' in one('#prProof pre').inner_text()
        fit(p)
        click('#prHint')
        click('.prRef summary')
        with p.expect_response('**/api/properties/archive') as req:
            click('#prRead')
        one('#prReport[data-mode=reference][data-state=exact]').wait_for()
        r=req.value.json()
        assert r['passed'] and r['pair'][1]['fails']==[c['last']]
        assert one('#prStale').is_visible()
        click('#prLoad')
        assert code.input_value()==c['reference']
        click('[data-pr-mode="0"]')
        assert one('#prFail').is_disabled()
        one('#prTick').select_option('0')
        assert one('#prPrev').is_disabled()
        click('#prNext')
        assert one('#prSample').get_attribute('data-tick')=='1'
        click('#prPrev')
        click('#prPlan')
        assert one('#prSample').get_attribute('data-tick')==str(c['last'])
        click('[data-pr-mode="1"]')
        click('#prFail')
        one(f'#prSample[data-mode="1"][data-tick="{c["last"]}"]').wait_for()
        assert '违例' in one('#prSample').inner_text()
        if name=='keep-word':
            click('#prPending')
            sample=one('#prSample').inner_text()
            assert '0xA001 → 0xB001' in sample and 'src 0 → 1' in sample and '第 5 拍' in sample
            one('#prRows').scroll_into_view_if_needed()
            p.screenshot(path=OUT/f'properties-hold-{width}.png')
            code.fill('valid && !ready |=> valid && $stable({src,data})')
            code.press('Control+Enter')
            one('#prError').filter(has_text='拼接').wait_for()
            assert not one('#prReport').count()
            code.fill(c['reference'])
            code.press('Control+Enter')
            one('#prReport[data-mode=preview][data-state=exact]').wait_for()
        if name=='idle-count':
            assert '255 → 256' in one('#prSample').inner_text()
            for btn,key in [('prSource','source'),('prDownload','log'),('prExport',None)]:
                with p.expect_download() as dl:click('#'+btn)
                raw=dl.value.path().read_text('utf8')
                if key:assert raw==r[key]
                else:assert r['sha'] in raw and c['title'] in raw and '257' in raw
            for btn in ['#prView','#prLog']:
                click(btn)
                one('#dialog .codebody').wait_for()
                p.keyboard.press('Escape')
        fit(p)
        assert not one('#prAttach').count() and not state(p).get('predict',{}).get(name)
        p.reload()
        one('#prReport[data-mode=preview][data-state=exact]').wait_for()
        assert code.input_value()==c['reference']
        click('#prReset')
    print('PASS',width,'px, four rule matrices, eight XSim archives, source and evidence downloads, cycle navigation, invalid syntax, restoration',flush=True)


def live(p):
    visit(p,'properties/keep-word')
    one=p.locator
    click=lambda s:one(s).click()
    with p.expect_response('**/api/properties',timeout=180000) as res:
        click('#prRun')
    assert res.value.ok and not res.value.json()['passed'],res.value.status
    one('#prReport[data-mode=live][data-state=different]').wait_for()
    assert state(p)['wrong']['keep-word']
    assert not one('#prTicket').count()
    click('#prHint')
    click('.prRef summary')
    click('#prFill')
    assert one('#prAttach').is_disabled()
    with p.expect_response('**/api/properties',timeout=180000) as res:
        click('#prRun')
        one('#prBusy').filter(has_text='XSim').wait_for()
        visit(p,'lesson/sva-hold')
    assert res.value.ok,res.value.status
    data=res.value.json()
    assert data['passed'] and not data['matrix']['different']
    visit(p,'properties/keep-word')
    one('#prReport[data-mode=live][data-state=passed]').wait_for()
    assert one('#prCount').inner_text()=='1 / 4'
    assert not state(p)['wrong'].get('keep-word')
    click('#prAttach')
    click('#prAttach')
    assert state(p)['works']['7'].count(data['sha'])==1
    one('#prCode').fill('1 |=> valid')
    assert one('#prAttach').is_disabled() and one('#prTicket').is_disabled()
    click('#prLoad')
    click('#prTicket')
    one('#ticketLab[data-state=locked]').wait_for()
    assert data['sha'] in one('#diagnosis').input_value()
    click(f'[data-action="evidence:{answer}"]')
    one('#ticketLab[data-state=ready]').wait_for()
    click('#ticketPreview')
    assert data['sha'] in one('#ticketMarkdown').inner_text()
    p.keyboard.press('Escape')
    click('[data-action=storage]')
    with p.expect_download() as dl:click('[data-action=export]')
    restored=p.context.browser.new_page()
    visit(restored,'home')
    restored.locator('[data-action=storage]').click()
    restored.locator('#restore').set_input_files(dict(name='backup.json',mimeType='application/json',buffer=dl.value.path().read_bytes()))
    restored.wait_for_function("JSON.parse(localStorage.getItem('ic-academy.v1')||'{}').predict?.['keep-word']")
    for k in ('propDrafts','analysis','works'):assert state(p)[k]==state(restored)[k],k
    restored.close()
    print('PASS XSim wrong then corrected, navigation during simulation, stale attachments blocked, week 8 deduplication, router ticket integration, backup and restoration',flush=True)


def check(use_live):
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(channel='chrome')
        for width in [320,390,1360]:
            p=browser.new_page(viewport=dict(width=width,height=900))
            errors=[]
            p.on('pageerror',lambda err:errors.append(err.stack))
            p.set_default_timeout(9000)
            visit(p,'home')
            if width==320:p.locator('[data-action=theme]').click()
            check_archive(p,width)
            if use_live and width==1360:live(p)
            assert not errors,errors
            p.close()
        browser.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--live',action='store_true')
    with tempfile.TemporaryDirectory() as history:
        srv=server.make_server(0,Path(history))
        base=f'http://127.0.0.1:{srv.server_port}/'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:check(ap.parse_args().live)
        finally:srv.shutdown();srv.server_close()
