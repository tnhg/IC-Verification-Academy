"""Portfolio E2E. No simulator jobs and no student profiles are touched."""
import json
from pathlib import Path
from urllib.request import urlopen
import sys
from playwright.sync_api import sync_playwright

BASE='http://127.0.0.1:'+(sys.argv[1] if len(sys.argv)>1 else '38180')+'/'
LIB=json.load(urlopen(BASE+'api/library'))
SHOTS=Path(__file__).resolve().parents[1]/'output/playwright'
STATE='ic-academy.v1'


def check(browser,width,full=False):
    p=browser.new_page(viewport={'width':width,'height':910})
    p.set_default_timeout(8500)
    p.route('**/api/library',lambda r:r.fulfill(json=dict(LIB,xsim=False)))
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.method=='POST' else None)
    def visit(j=None,k=0):
        suffix='/'+str(j+1)+'/'+str(k+1) if j is not None else ''
        p.goto(BASE+'#/core'+suffix)
        p.locator('.coCatalog' if j is None else f'#coToday[data-co="{j}.{k}"]').wait_for()
        if j is not None and LIB['core'][j]['days'][k].get('source'):
            p.locator('#coSource[data-status=ready]').wait_for()
        bounds()
    def bounds():
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(p.url,width)
    def read():
        return json.loads(p.evaluate('k=>localStorage.getItem(k)',STATE))
    def action(k):
        p.locator('[data-core="'+k+'"]').first.click()
    def save(name):
        p.screenshot(path=SHOTS/f'core-{name}-{width}.png')
    visit()
    assert p.locator('.coItem').count()==12
    save('cover')
    count=0
    for j,u in enumerate(LIB['core'] if full else LIB['core'][:1]):
        for k,d in enumerate(u['days']):
            visit(j,k)
            if j==k==0:
                p.locator('.coResources a').first.click()
                p.locator('#coBack a').click()
                p.locator('#coToday[data-co="0.0"]').wait_for()
            s=d.get('source')
            if s:
                lines=p.locator('.coLine')
                assert lines.count()==s['end']-s['start']+1
                choice=lines.locator('code').all_text_contents()
                selected=next(i for i,x in enumerate(choice) if x.strip())
                if (j,k)==(0,2):selected=75-s['start']
                if (j,k)==(0,4):selected=33-s['start']
                ln=selected+s['start']
                action('pin:'+str(ln))
                p.locator(f'.coLine[data-core="pin:{ln}"][aria-pressed=true]').wait_for()
                assert f'L{ln}' in p.locator('#coPins').inner_text()
                assert read()['core']['work'][str(j)]['pins'][-1]==dict(day=k,line=ln,digest=s['digest'])
                if j==0 and k==2:
                    save('entry')
                    action('unpin:0')
                    assert not read()['core']['work']['0']['pins']
                    action('pin:75')
                    action('write')
                    p.locator('#coDraft').fill('首笔预测 1100 0001 <仅为草稿>')
                count+=1
            action('mark')
            assert len(read()['core']['work'][str(j)]['days'])==k+1
            bounds()
        if j==0:
            p.locator('#coPins a').filter(has_text='L75').click()
            p.locator('[data-core="pin:75"].coLit').wait_for()
            assert 0<p.locator('[data-core="pin:75"]').bounding_box()['y']<p.viewport_size['height']
            p.locator('#coPins a').filter(has_text='L75').click()
            assert 0<p.locator('[data-core="pin:75"]').bounding_box()['y']<p.viewport_size['height']
            action('wrap')
            bounds()
            visit(0,4)
            assert '1100 0001' in p.locator('#coDraft').input_value()
        p.locator('#coDraft').fill('自测稿 '+str(j)+'\n只查阅归档及推演。<未复跑>')
        p.locator('#coDefense').fill('面试追问的个人回答 '+str(j))
        for box in p.locator('.coCriteria input').all():
            box.check()
        a=u['quiz']['answer']
        action('answer:'+str((a+1)%3))
        assert p.locator('#coQuiz .bad').count()==1
        action('answer:'+str(a))
        assert p.locator('#coQuiz .right').count()>=1
        assert p.locator('#coChecklist .pass').count()==6
        assert not read()['done'] and not read()['predict'] and not read()['ran']
        assert not read()['works'] and not read()['checks']
    visit()
    assert p.locator('.coItem .ic').count()==(12 if full else 1)
    if not full:
        assert p.locator('.coHero .primary').get_attribute('href')=='#/core/2/1'
    else:
        assert '回看' in p.locator('.coHero .primary').inner_text()
    with p.expect_download() as f:
        action('exportAll')
    out=f.value.path().read_text(encoding='utf-8-sig')
    assert 'L75' in out and 'L33' in out and 'SendSingleByte' in out and 'Sent out' in out
    assert out.count('固定提交')==count and out.count('### 面试追问')==(12 if full else 1)
    visit(0,4)
    p.locator('[data-action=theme]').click(force=True)
    p.reload()
    p.locator('#coSource[data-status=ready]').wait_for()
    assert p.locator('#coDraft').input_value().endswith('<未复跑>')
    assert p.locator('#coChecklist .pass').count()==6
    bounds()
    save('result')
    backup=read()
    x=backup['core']['work']['0']
    x['pins'].append({'day':2,'line':74,'digest':'not-a-hash'})
    x['pins'].append(dict(x['pins'][0],line=10**8))
    x['checks']+=[100,-4,'<html>']
    x['days']+=['sunday',-12,9]
    p.evaluate('k=>localStorage.removeItem(k)',STATE)
    p.reload()
    p.locator('[data-action=storage]').evaluate('el=>el.click()')
    p.locator('#restore').set_input_files(dict(name='portfolio.json',mimeType='application/json',
        buffer=json.dumps({'version':1,'data':backup}).encode()))
    p.locator('#coChecklist .pass').first.wait_for()
    w=read()['core']['work']['0']
    assert len(w['checks'])==3 and len(w['days'])==5 and len(w['pins'])==len(x['pins'])-2
    assert not read()['done'] and not read()['ran'] and not read()['works']
    assert not errors,errors
    if full:
        proof=LIB['core'][0]['days'][4]['source']
        key=next(p['logKey'] for p in LIB['projects'] if p['id']==proof['project'])
        p.route('**/api/text/'+key,lambda r:r.fulfill(json={'text':'different evidence'}))
        p.reload()
        p.locator('#coSource[data-status=error]').wait_for()
        assert p.locator('.coLine').count()==0
        leaks=[]
        p.on('download',lambda d:leaks.append(d.suggested_filename))
        action('export')
        p.locator('#toast').get_by_text('未导出',exact=False).wait_for()
        assert not leaks and not errors
    print('PASS portfolio',width,count,'verified references, citations, edited work, quiz, progress, export, backup and separated credit',flush=True)
    p.context.close()


if __name__=='__main__':
    SHOTS.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome')
        for size in [390,320,1440]:
            check(b,size,size==390)
        b.close()
