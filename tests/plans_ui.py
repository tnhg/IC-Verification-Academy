"""Full student flow for the verification plan worksheets. Does not submit simulator jobs."""
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

BASE='http://127.0.0.1:'+(sys.argv[1] if len(sys.argv)>1 else '38180')+'/'
DB=json.load(urlopen(BASE+'api/library'))
SHOTS=Path(__file__).resolve().parents[1]/'output/playwright'
KEY='ic-academy.v1'


def run(browser,width):
    p=browser.new_page(viewport={'width':width,'height':900})
    p.set_default_timeout(7000)
    errors=[]
    p.on('request',lambda r:errors.append(r.url) if r.method=='POST' else None)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.route('**/api/library',lambda r:r.fulfill(json=dict(DB,xsim=False)))
    def state():
        return json.loads(p.evaluate('k=>localStorage.getItem(k)',KEY))
    def fit():
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(p.url,width)
    def act(key):
        p.locator('[data-plan="'+key+'"]').click()
    def select(k,v):
        p.locator(f'[data-pl-option="{k}"][value="{v}"]').check()
    def visit(t,j):
        p.goto(BASE+'#/plans/'+t['id']+'/'+str(j+1))
        p.locator(f'#planBench[data-key="{t["id"]}"][data-index="{j+1}"][data-state=ready]').wait_for()
        fit()
    def shot(s):
        p.screenshot(path=SHOTS/f'plan-{s}-{width}.png')
    p.goto(BASE+'#/plans')
    p.locator('#planShelf').wait_for()
    assert p.locator('#planShelf .plBox').count()==3
    fit()
    shot('overview')
    for i,t in enumerate(DB['plans']):
        for j,point in enumerate(t['points']+[None]):
            visit(t,j)
            q=point or t['closure']
            first=(i,j)==(0,0)
            if first:
                shot('start')
                act('grade')
                assert '还需要填写' in p.locator('#plResult h3').inner_text()
                assert p.locator('#plResult [data-plan^="gap:"]').count()>=7
                assert p.locator('#plResult details').count()==0
                assert 0<=p.locator('#plResult').bounding_box()['y']<p.viewport_size['height']
                act('gap:spec')
                assert p.evaluate("document.activeElement.dataset.plOption")== 'spec'
            if point:
                select('spec',next(k for k,s in enumerate(t['spec']) if s['id']==point['requirement']))
                target=next(s for s in t['sources'] if s['id']==point['hit'])
                for k,a in enumerate(q['expected']):
                    field=p.locator(f'[data-pl-number="{k}"]')
                    if first and not k:
                        for invalid in ['','0b102','2','-1','1.0','0x01']:
                            field.fill(invalid)
                            act('grade')
                            assert '先写期望值' in p.locator('#plForm').inner_text()
                            assert p.locator('#plResult .plGaps').filter(has_text=a['label']).count()==1
                    value=a['answer']
                    if a['radix']==16:
                        value='0x'+value.lower()
                    if a['radix']==2:
                        value='0b'+value.lstrip('0') if '1' in value else '0'
                    if a['radix']==10:
                        value='0'+value
                    field.fill(value)
            else:
                target=next(s for s in t['sources'] if s['id']==q['first']['source'])
            for k in (['stimulus','observe','check','cover'] if point else ['defect','gap','action']):
                select(k,q[k]['answer'])
            act('locate')
            if first:
                alt=next(s for s in t['sources'] if s['kind']=='base' and s['id']!=target['id'])
                p.locator('.plSwitch button').last.click()
                assert p.locator('#plSource').input_value()!=alt['id']
                p.locator('.plSwitch button').first.click()
                assert p.locator('#plSource').input_value()==alt['id']
                p.select_option('#plSource',value=alt['id'])
                p.locator(f'[data-pl-line="{alt["line"]}"]').click()
                act('back')
                act('grade')
                assert p.locator('#plResult .plMiss').count()==1
                act('reveal')
                assert p.locator('#plSource').input_value()==alt['id']
            p.select_option('#plSource',value=target['id'])
            ln=target['line']
            p.locator(f'[data-pl-line="{ln}"]').click()
            assert f'L{ln}' in p.locator('#plSelected').inner_text()
            if i==1 and j==0:
                shot('source')
            act('back')
            if not point:
                act('grade')
                assert '再写一段' in p.locator('#plResult').inner_text()
                p.locator('#plOpinion').fill('已验收部分场景。<复核后追加> 0x0F')
            act('grade')
            assert '该步已核对' in p.locator('#plResult h3').inner_text()
            assert p.locator('#plResult .plMiss').count()==0
            assert p.locator('#plMark').inner_text().startswith(str(j+1)+' /')
            assert state()['plans'][t['id']][str(j)]['reviewed']
            fit()
            if first:
                assert '00000001' in p.locator('#plResult').inner_text()
                select('check',(point['check']['answer']+1)%3)
                assert p.locator('#plResult .plReview').count()==0
                assert p.locator('#plMark').inner_text().startswith('0 /')
                select('check',point['check']['answer'])
                act('grade')
                p.reload()
                p.locator('#planBench[data-state=ready]').wait_for()
                assert '该步已核对' in p.locator('#plResult h3').inner_text()
            if not point:
                shot('close-'+t['id'])
                with p.expect_download() as packet:
                    act('export')
                out=packet.value.path().read_text('utf-8-sig')
                assert t['title'] in out and '<复核后追加>' in out and '待核对' not in out
                assert 'L'+str(q['first']['line']) in out
                assert all(r['title'] in out for r in t['points'])
    data=state()
    assert not any(data[k] for k in ['done','ran','predict','works','checks','diagnosed'])
    p.locator('[data-action=theme]').evaluate('b=>b.click()')
    p.locator('[data-action=storage]').evaluate('b=>b.click()')
    with p.expect_download() as dl:
        p.locator('[data-action=export]').click()
    saved=json.loads(dl.value.path().read_text('utf-8-sig'))
    saved['data']['plans']['bogus']={'0':{}}
    saved['data']['plans']['spi-plan']['0']['evidence']['digest']='bad'
    p.evaluate('k=>localStorage.removeItem(k)',KEY)
    p.reload()
    p.locator('#planBench[data-state=ready]').wait_for()
    act('locate')
    act('grade')
    assert p.locator('#plResult .plGaps').count()==1
    p.locator('[data-action=storage]').evaluate('b=>b.click()')
    p.locator('#restore').set_input_files({'name':'plan.json','mimeType':'application/json',
                                         'buffer':json.dumps(saved).encode()})
    p.locator('#plResult h3').wait_for()
    assert '该步已核对' in p.locator('#plResult h3').inner_text()
    assert 'bogus' not in state()['plans'] and not state()['plans']['spi-plan']['0']['evidence']
    if width==390:
        leaks=[]
        p.on('download',lambda d:leaks.append(d.suggested_filename))
        t=DB['plans'][-1]
        key=next(f['key'] for f in DB['faults'] if f['project']==t['project'])
        p.route('**/api/text/'+key,lambda r:r.fulfill(json={'text':'changed trace'}))
        act('export')
        p.get_by_text('证据文件核对失败',exact=False).first.wait_for()
        p.reload()
        p.locator('#planBench[data-state=error]').wait_for()
        assert not leaks and not p.locator('#plForm').count()
    assert not errors,errors
    print('PASS',width,'all 7 test points and 3 reviews, radix, stale answers, supporting lines, opinion, export and restore',flush=True)
    p.context.close()


if __name__=='__main__':
    SHOTS.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome')
        for size in (390,1440,320):
            run(b,size)
        b.close()
