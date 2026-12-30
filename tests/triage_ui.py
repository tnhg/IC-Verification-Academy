"""End-to-end student handoff, with no simulator jobs and no persistent learner profile.

    python tests/triage_ui.py           # start a temporary server
    python tests/triage_ui.py 38180     # use a running server
"""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
SHOTS = ROOT/'output/playwright' if Path(__file__).parent.name=='tests' else Path(__file__).parent/'shots'
KEY = 'ic-academy.v1'
# Independent results in order of delivery: decisive line, decimal value, action, prior issue.
EXPECTED = {
    'gate-build':(5,6,'build',None),
    'count-a':(47,2,'pass',None),
    'count-b':(43,4,'issue',None),
    'count-c':(45,2,'merge','count-b'),
    'count-d':(43,1,'issue',None),
    'count-e':(47,5,'hold',None),
    'spi-mode':(41,0,'detect',None),
}


@contextmanager
def serve():
    if len(sys.argv)>1:
        yield f'http://127.0.0.1:{int(sys.argv[1])}/'
        return
    sys.path.insert(0,str(ROOT))
    import server
    assert Path(server.__file__).resolve()==ROOT/'server.py'
    with TemporaryDirectory() as d:
        service=server.make_server(0,Path(d))
        thread=Thread(target=service.serve_forever,daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{service.server_port}/'
            assert not service.batches.history()
        finally:
            service.shutdown()
            thread.join(timeout=5)
            service.server_close()


def get(url):
    with urlopen(url,timeout=15) as resp:
        return json.load(resp)


def evidence(base,db):
    cases=db['triage']['cases']
    assert [t['id'] for t in cases]==list(EXPECTED)
    texts={}
    for t in cases:
        for source in (t['log'],t['code'],*t['controls']):
            key=source['key']
            if key not in texts:
                texts[key]=get(base+'api/text/'+key)['text'].replace('\r\n','\n')
            actual=texts[key]
            assert sha256(actual.encode()).hexdigest()==source['digest']
            lines=actual.splitlines()
            assert 1<=source['start']<=source['line']<=source['end']<=len(lines)
            assert lines[source['line']-1].strip()
    return texts


def run(browser,base,db,texts,width):
    cases={c['id']:c for c in db['triage']['cases']}
    errors=[]
    p=browser.new_page(viewport={'width':width,'height':750 if width<400 else 930})
    p.set_default_timeout(9000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    def on_api(r):
        if r.request.method!='GET':
            errors.append((r.request.method,r.request.url))
            return r.abort()
        if r.request.url==base+'api/library':
            return r.fulfill(json={**db,'xsim':False})
        r.continue_()
    p.route('**/api/**',on_api)
    q=p.locator
    def state():
        return json.loads(p.evaluate('k=>localStorage.getItem(k)',KEY))
    def fit():
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,p.url)
    def shot(label):
        p.screenshot(path=SHOTS/f'triage-{label}-{width}.png')
    def loaded(name):
        q(f'#triage[data-id="{name}"][data-state=ready]').wait_for()
        fit()
    def visit(name):
        p.goto(base+'#/runs/triage/'+name)
        loaded(name)
    def choose(n):
        q(f'#trLog button[data-row="{n}"]').click()
    def action(name):
        q(f'[data-decide="{name}"]').click()
    def row(s):
        return texts[s['key']].splitlines()[s['line']-1]
    def check():
        q('#trCheck').click()
        q('#trFeedback .feedback').first.wait_for()
        q('#trCheck:enabled').wait_for()
    def export(button):
        with p.expect_download() as dl:
            q(button).click()
        return dl.value.path().read_text(encoding='utf-8-sig')
    def storage():
        q('[data-action=storage]').evaluate('b=>b.click()')
    def restore(data):
        storage()
        q('#restore').set_input_files(dict(name='triage.json',mimeType='application/json',
                                            buffer=json.dumps(data).encode()))

    p.goto(base+'#/runs/triage')
    loaded('gate-build')
    assert q('#trQueue .trCase').count()==len(EXPECTED)
    assert not q('#trFeedback .trAnswer').count()
    shot('start')
    if width==320:
        q('#trSelect').select_option('count-d')
        loaded('count-d')
        q('#trSelect').select_option('gate-build')
        loaded('gate-build')
    if width==1440:
        q('#trQueue .trCase').last.click()
        loaded('spi-mode')
        q('#trQueue .trCase').first.click()
        loaded('gate-build')
    for i,(key,(line,value,decision,group)) in enumerate(EXPECTED.items()):
        t=cases[key]
        loaded(key)
        assert q('#trLog [data-row]').count()==t['log']['end']-t['log']['start']+1
        assert q('#trActions button').count()==6
        assert not q('#trFeedback .trControl').count()
        assert q('.trFoot a').count()==len(t['lessonIds'])
        assert t['command'] in q('.trIntro').text_content()
        q('#trSource summary').click()
        assert q(f'#trCode [data-row="{t["code"]["line"]}"] code').text_content()==row(t['code'])
        q('#trSource summary').click()
        if key=='gate-build':
            check()
            assert not q('#trFeedback .trAnswer').count()
            q('#trSearch').fill('non-matching-value')
            assert q('#trLog button:visible').count()==0
            q('#trSearch').fill('eRRor:')
            assert q('#trLog button:visible').count()==2
            choose(6)
            choose(6)
            assert not q('#trLog [aria-pressed=true]').count()
            choose(6)
            q('#trClear').click()
            assert q('#trLog [aria-pressed=true]').count()==1
            for invalid in ('','-1','0x6','6.0','1e2','1234567890123'):
                q('#trNumber').fill(invalid)
                check()
                assert '十进制' in q('#trFeedback').inner_text()
                assert state()['triage'][key]['tries']==0
            q('#trNumber').fill('6')
            action('build')
            check()
            assert q('#trFeedback .bad').count() and not q('#trFeedback .trAnswer').count()
            check()
            q('#trFeedback details summary').first.click()
            assert t['why'] in q('#trFeedback').inner_text()
            q('#trNote').fill('保留交接意见')
            q('#trReset').click()
            assert q('#trNote').input_value()=='保留交接意见'
            assert not q('#trNumber').input_value() and not q('#trLog [aria-pressed=true]').count()
            assert not q('#trFeedback .trAnswer').count()
        choose(line)
        assert f'L{line}' in q('#trPick').inner_text()
        assert q('#trLog [aria-pressed=true] code').text_content()==row(t['log'])
        q('#trNumber').fill('0'+str(value))
        if key=='count-d':
            action('merge')
            q('#trGroup').select_option('count-b')
            q('#trPair .trFocus').wait_for()
            assert 'dut=2 monitor=1' in q('#trPair .trFocus').inner_text()
            assert 'dut=1 monitor=2' in q('#trLog [aria-pressed=true]').inner_text()
            check()
            assert q('#trFeedback .bad').count() and state()['triage'][key]['checked']
        action(decision)
        if group:
            check()
            assert '原单' in q('#trFeedback').inner_text()
            q('#trGroup').select_option('count-a')
            q('#trPair .trFocus').wait_for()
            check()
            assert q('#trFeedback .bad').count()==1
            q('#trGroup').select_option(group)
            q('#trPair .trFocus').wait_for()
            assert row(cases[group]['log']) in q('#trPair .trFocus').inner_text()
            shot('pair')
        else:
            assert q('#trMatch').is_hidden()
        check()
        q('#triage[data-passed=true]').wait_for()
        assert q('#trQueue progress').get_attribute('value')==str(i+1)
        assert t['why'] in q('#trFeedback').inner_text()
        assert q('#trFeedback .trControl').count()==len(t['controls'])
        for j,ctrl in enumerate(t['controls']):
            card=q('#trFeedback .trControl').nth(j)
            card.locator('summary').click()
            assert row(ctrl)==card.locator('.trFocus code').text_content()
            fit()
            if key=='count-d' and j==0:
                shot('control')
        note=f'<复核> {key} L{line}，标注原文与待复测范围。'
        q('#trNote').fill(note)
        assert state()['triage'][key]['note']==note
        assert q('#triage').get_attribute('data-passed')=='true'
        if key=='count-b':
            q('#trNumber').fill('3')
            assert q('#triage').get_attribute('data-passed')=='false'
            draft=export('#trExport')
            assert '尚未核对通过' in draft and '未处理' in draft
            q('#trNumber').fill('4')
            check()
            p.reload()
            loaded(key)
            assert q('#trNote').input_value()==note
            assert q('#triage').get_attribute('data-passed')=='true'
        if i+1<len(cases):
            q('#trFeedback a.primary').click()
    out=export('#trFinish')
    assert not any(x in out for x in ['尚未核对通过','未处理','尚未填写'])
    assert '关联 03' in out and cases['spi-mode']['commit'] in out
    for t in cases.values():
        s=t['log']
        assert s['path']+' L'+str(s['line']) in out and row(s) in out and s['digest'] in out
        assert t['command'] in out and '<复核> '+t['id'] in out
    assert not any(state()[k] for k in ('done','ran','predict','works','checks','diagnosed'))
    if width==320:
        q('[data-action=theme]').evaluate('b=>b.click()')
        p.locator('html.dark').wait_for()
        fit()
        shot('dark')
    if width==390:
        storage()
        incoming=json.loads(export('[data-action=export]'))
        draft=incoming['data']['triage']
        draft['ghost']={}
        draft['count-a']['rev']='old'
        draft['count-c']['group']='count-d'
        p.evaluate('k=>localStorage.removeItem(k)',KEY)
        p.reload()
        loaded('spi-mode')
        restore(incoming)
        q('#triage[data-passed=true]').wait_for()
        imported=state()['triage']
        assert 'ghost' not in imported and 'count-a' not in imported
        assert not imported['count-c']['group']
        assert imported['count-b']['note'].startswith('<复核>')
        visit('count-c')
        assert q('#triage').get_attribute('data-passed')=='false'
        visit('count-d')
        leaks=[]
        p.on('download',lambda d:leaks.append(d.suggested_filename))
        for src in ('code','control','log'):
            case=cases['count-d']
            ref=case['controls'][-1] if src=='control' else case[src]
            url=base+'api/text/'+ref['key']
            p.route(url,lambda r:r.fulfill(json={'text':texts[ref['key']]+'tampered\n'}))
            if src=='control':
                q('#trNumber').fill('1')
                check()
                assert '记录已变化' in q('#trFeedback').inner_text()
                assert q('#triage').get_attribute('data-passed')=='false'
                q('#trExport').click()
                p.get_by_text('未导出',exact=False).first.wait_for()
            p.reload()
            q('#triage[data-state=invalid]').wait_for()
            assert q('#trCheck').is_disabled() and q('#trNote').is_disabled()
            p.unroute(url)
            p.reload()
            loaded('count-d')
        assert not leaks,leaks
    assert not errors,errors
    print('PASS',width,'seven handoffs, disambiguation, controls, notes and archived evidence',flush=True)
    p.context.close()


if __name__=='__main__':
    SHOTS.mkdir(parents=True,exist_ok=True)
    with serve() as base,sync_playwright() as pw:
        db=get(base+'api/library')
        texts=evidence(base,db)
        browser=pw.chromium.launch(channel='chrome')
        for width in (390,320,1440):
            run(browser,base,db,texts,width)
        browser.close()
