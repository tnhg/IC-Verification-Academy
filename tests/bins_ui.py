"""Walk every coverage experiment, inspect measurements, and optionally run real XSim."""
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
DB=server.bins.catalog()


def state(p):
    return p.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1'))||{}")


def goto(p,route):
    p.goto(base+'#/'+route)
    p.locator(f'#main[data-route="{route}"]').wait_for()
    if route.startswith('bins/'):p.locator('#bnReport').wait_for()


def fit(p):
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),p.url
    assert p.locator('#binLab').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),p.url
    assert p.locator('.bnGrid button').evaluate_all('els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)'),p.url


def change(p,fn):
    with p.expect_response('**/api/bins/preview') as req:fn()
    assert req.value.ok,req.value.status
    p.locator('#bnReport[data-mode=preview]').wait_for()
    p.locator('#bnBusy').wait_for(state='hidden')
    return req.value.json()


def offline(p,w):
    one=p.locator
    click=lambda x:one(x).click()
    goto(p,'path')
    click('#binRoute a[href="#/bins/bin-gate"]')
    one('#bnReport').wait_for()
    for c in DB:
        name=c['id']
        goto(p,'lesson/'+c['lesson'])
        one(f'a[href="#/bins/{name}"]').first.click()
        one('#bnReport[data-correct=false][data-mode=preview]').wait_for()
        fit(p)
        click('#bnStarter')
        one('#bnReport[data-mode=starter][data-correct=false]').wait_for()
        assert one('.bnGrid').is_visible()
        click('#bnProof summary')
        assert 'CHECK n=' in one('#bnProof pre').inner_text()
        click('#bnRange')
        one('#bnRow').select_option('1')
        assert one('#bnPrev').is_disabled()
        click('#bnNext')
        assert one('#bnSample').get_attribute('data-item')=='2'
        click('#bnPrev')
        click('#bnLast')
        assert one('#bnNext').is_disabled()
        click('#bnRange')
        if name=='bin-gate':
            click('#bnFirst')
            assert one('#bnSample').get_attribute('data-diff')=='true'
            assert one('.bnSummary b').last.inner_text()=='100%'
            change(p,lambda:click('[data-bn-value=en]'))
            r=change(p,lambda:click('[data-bn-value=ready]'))
            assert r['correct'] and r['samples']==2 and r['hits']==2
            assert one('.bnSummary b').last.inner_text()=='50%'
        elif name=='bin-space':
            for attr in ('[data-bn-key=accepted][data-bn-value=true]','[data-bn-value="0"]','[data-bn-value="5"]'):
                r=change(p,lambda:click(attr))
            assert r['correct'] and r['counts']==[0,4,1,1,4,0]
            click('[data-bn-cell="4"]')
            assert one('#bnBucket button').count()==4
            one('#bnBucket button').last.click()
            assert '沿前' in one('#bnSample').inner_text()
            one('#bnControls').scroll_into_view_if_needed()
            p.screenshot(path=OUT/f'bins-space-{w}.png')
        elif name=='bin-twice':
            r=change(p,lambda:click('[data-bn-value="2"]'))
            assert not r['correct'] and r['hits']==2
            for i,k in enumerate(c['reference']['steps']):
                if k!=c['starter']['steps'][i]:
                    r=change(p,lambda:one(f'[data-bn-step="{i}"]').select_option(k))
            assert r['correct'] and r['threshold']==2
        else:
            change(p,lambda:one('#bnCut').select_option('3'))
            for t in ('close-r0','close-r8','close-w3','close-w4'):
                r=change(p,lambda:click('[data-bn-value="'+t+'"]'))
            assert r['correct'] and r['hits']==12 and r['total']==12
            r=change(p,lambda:click('[data-bn-value=close-r4]'))
            assert not r['correct'] and r['hits']==12
            change(p,lambda:click('#bnUndo'))
            click('#bnRange')
            one('#bnRow').select_option('34')
            assert '整段 38 项' in one('#bnVerdict').inner_text() and '8 / 12' in one('.bnSummary').inner_text()
            click('#bnProof summary')
            click('#bnNext')
            assert one('#bnProof pre').is_visible()
            calls=[]
            p.on('request',lambda req:calls.append(req.url) if req.method=='POST' and req.url.endswith('/api/batches') else None)
            click('#bnBridge')
            one('#coverageAction').wait_for()
            assert set(one('[data-cover]:checked').evaluate_all('xs=>xs.map(x=>x.dataset.cover)'))=={'close-r0','close-r8','close-w3','close-w4'}
            assert not calls
            one('a[href="#/bins/bin-waits"]').first.click()
            one('#bnReport[data-mode=preview]').wait_for()
        one('#bnReport[data-correct=true]').wait_for()
        fit(p)
        p.reload()
        one('#bnReport[data-correct=true]').wait_for()
        change(p,lambda:click('#bnReset'))
        click('#bnHint')
        click('.bnHelp summary')
        with p.expect_response('**/api/bins/archive') as req:click('#bnRead')
        one('#bnReport[data-mode=reference][data-correct=true]').wait_for()
        r=req.value.json()
        assert one('#bnStale').is_visible()
        click('#bnLoad')
        assert one('#bnStale').is_hidden()
        assert not state(p)['predict'].get(name)
        click('#bnModel summary')
        assert 'cross op' in one('#bnModel pre').inner_text()
        for btn,key in [('#bnSource','source'),('#bnDownload','log'),('#bnExport',None)]:
            with p.expect_download() as dl:click(btn)
            raw=dl.value.path().read_text('utf8')
            if key:assert raw==r[key]
            else:assert r['sha'] in raw and c['title'] in raw
        fit(p)
        change(p,lambda:click('#bnReset'))
    print('PASS',w,'px, archives, all edits, history and reset, steps, exclusions, thresholds, budgets and downloads',flush=True)


def live(p):
    one=p.locator
    click=lambda x:one(x).click()
    goto(p,'bins/bin-twice')
    with p.expect_response('**/api/bins',timeout=200000) as req:click('#bnRun')
    one('#bnReport[data-mode=live][data-correct=false]').wait_for()
    assert state(p)['wrong']['bin-twice'] and not req.value.json()['passed']
    click('#bnHint')
    click('.bnHelp summary')
    change(p,lambda:click('#bnFill'))
    assert not one('#bnAttach').count()
    with p.expect_response('**/api/bins',timeout=200000) as req:
        click('#bnRun')
        assert one('#bnReset').is_disabled()
        goto(p,'lesson/sv-at-least')
    d=req.value.json()
    assert d['passed'] and d['samples']==13
    goto(p,'bins/bin-twice')
    one('#bnReport[data-mode=live][data-correct=true]').wait_for()
    assert not state(p)['wrong'].get('bin-twice') and one('#bnCount').inner_text()=='1 / 4'
    click('#bnAttach')
    click('#bnAttach')
    assert state(p)['works']['7'].count(d['sha'])==1
    click('[data-action=storage]')
    with p.expect_download() as dl:click('[data-action=export]')
    data=json.loads(dl.value.path().read_text('utf-8-sig'))
    new=p.context.browser.new_page()
    goto(new,'home')
    new.locator('[data-action=storage]').click()
    new.locator('#restore').set_input_files(dict(name='backup.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    new.get_by_text('已合并学习记录',exact=True).wait_for()
    assert state(new)['predict'].get('bin-twice')
    assert state(new)['binDrafts']==state(p)['binDrafts']
    assert state(new)['works']==state(p)['works']
    new.close()
    print('PASS XSim retry, navigation during live run, evidence deduplication and restore',flush=True)


def check(use_live):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        for w in [320,390,1360]:
            p=browser.new_page(viewport=dict(width=w,height=915))
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            p.set_default_timeout(8500)
            goto(p,'home')
            if w==320:p.locator('[data-action=theme]').click()
            offline(p,w)
            if use_live and w==1360:live(p)
            assert not errors,errors
            p.close()
        browser.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--live',action='store_true')
    with tempfile.TemporaryDirectory() as tmp:
        srv=server.make_server(0,Path(tmp))
        base=f'http://127.0.0.1:{srv.server_port}/'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:check(ap.parse_args().live)
        finally:srv.shutdown();srv.server_close()
