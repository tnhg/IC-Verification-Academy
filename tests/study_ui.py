"""Exercise study continuity and memory in disposable Chrome contexts. No simulation jobs."""
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:' + (sys.argv[1] if len(sys.argv)>1 else '38180') + '/'
DB = json.load(urlopen(BASE+'api/library'))
SHOTS = Path(__file__).resolve().parents[1]/'output/playwright'
SHOTS.mkdir(parents=True,exist_ok=True)
STATE = 'ic-academy.v1'


def check(browser,width,offline):
    context=browser.new_context(viewport={'width':width,'height':870},timezone_id='Asia/Shanghai')
    page=context.new_page()
    errors=[]
    posts=[]
    page.set_default_timeout(8500)
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:posts.append(r.url) if r.method=='POST' else None)
    if offline:
        page.route('**/api/library', lambda r:r.fulfill(json=dict(DB,xsim=False)))
    def time(day):
        page.clock.set_fixed_time(day+'T09:00:00+08:00')
    time('2026-12-30')
    def st():
        return json.loads(page.evaluate('k=>localStorage.getItem(k)',STATE))
    def visit(route):
        page.goto(BASE+'#/'+route)
        name='/'.join(route.split('/')[:2])
        page.locator('#main[data-route="'+name+'"] h1').first.wait_for()
        bounds()
    def bounds():
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,page.url)
    def click(k):
        page.locator('[data-study="'+k+'"]').first.click()
    def shot(n):
        bounds()
        page.screenshot(path=SHOTS/f'{n}-{width}.png')
    visit('home')
    shot('study-home')
    visit('study')
    assert page.locator('[data-study="mode:read"]').get_attribute('aria-pressed')==str(offline).lower()
    shot('study-start')
    click('budget:15')
    for n in [0,1,3,4,2]:
        click('day:'+str(n))
    assert page.locator('.stDays [aria-pressed=true]').count()==1
    click('day:3')
    click('enable')
    assert st()['study']['prefs']=={'minutes':15,'days':[2,3],'live':not offline}
    assert page.locator('.stAgenda .stRow').count()==1
    shot('study-daily')
    page.locator('.stRow .primary').first.click()
    assert page.locator('#studyDock').get_attribute('data-key')=='l.edge.0'
    page.locator('[data-action="answer:0"]').click()
    assert st()['study']['memory']['edge']['pending']
    visit('study')
    assert '订正后同时完成自测' in page.locator('.stReviewLine').first.inner_text()
    assert page.locator('.stAgenda [data-step="l.edge.0"]').count()==0
    visit('lesson/edge')
    page.locator('[data-action="answer:1"]').click()
    assert st()['done']['edge'] and not st()['wrong']
    visit('study')
    assert '12 分钟' in page.locator('.stAgenda').inner_text()
    assert page.locator('.stAgenda .stRow').count()==0
    with page.expect_download() as f:
        click('export')
    output=f.value.path().read_text(encoding='utf-8-sig')
    assert '2026-12-31' in output and '第一次找错' in output and BASE in output
    visit('study/review')
    assert '2026-12-31' in page.locator('#studyReview').inner_text()
    assert page.locator('#stHistory details').count()==1
    page.locator('#stHistory summary').first.click()
    assert '和 D 一起改变' in page.locator('#stHistory').inner_text()
    time('2027-01-06')
    visit('home')
    assert page.locator('.hero .primary').get_attribute('href')=='#/study/review/edge'
    visit('study')
    assert '回忆' in page.locator('.stReviewLine').first.inner_text()
    page.locator('.stReviewLine').first.click()
    page.locator('[data-recall=edge]').wait_for()
    assert DB['revisit']['edge']['q'] in page.locator('.stPrompt').inner_text()
    shot('study-recall')
    click('answer:edge:0')
    assert not st()['wrong'] and st()['done']['edge']
    assert st()['study']['memory']['edge']['pending']
    visit('lesson/edge')
    page.locator('[data-action="answer:1"]').click()
    visit('study/review')
    assert '换个场景' in page.locator('.stPrompt').inner_text()
    click('answer:edge:2')
    m=st()['study']['memory']['edge']
    assert m['due']=='2027-01-07' and m['stage']==1 and m['errors']==2
    assert st()['study']['reviews']=={'2027-01-06':1}
    for d,k,nextdate in [('2027-01-07',2,'2027-01-10'),('2027-01-10',3,'2027-01-17'),
                         ('2027-01-17',4,'2027-01-31'),('2027-01-31',5,'')]:
        time(d)
        page.reload()
        page.locator('[data-recall=edge]').wait_for()
        click('answer:edge:'+('2' if k%2==0 else '1'))
        m=st()['study']['memory']['edge']
        assert (m['stage'],m['due'])==(k,nextdate),m
    visit('study/outline')
    page.locator('[data-unit="1"] summary').click()
    page.locator('[data-step="week.1.0"] .stTitle').click()
    for t in DB['weeks'][0]['tasks'][:2]:
        assert t in page.locator('#studyDock').inner_text()
    page.locator('#studyDock').get_by_text('定位本步').click()
    page.wait_for_function("""() => {
        const task=document.querySelector('#workSteps li').getBoundingClientRect()
        const header=document.querySelector('#header').getBoundingClientRect()
        return task.top>=header.height-1 && task.top<=header.height+40 && task.bottom<innerHeight
    }""")
    visit('weeks/9')
    page.locator('#work').fill('保留第九周进度')
    page.locator('.criterion input').first.check()
    visit('home')
    assert '第 9 周作品' in page.locator('.stBanner').inner_text()
    visit('weeks')
    assert page.locator('#work').input_value()=='保留第九周进度'
    assert page.locator('.criterion input').first.is_checked()
    visit('study/outline')
    page.locator('[data-unit="1"] summary').click()
    shot('study-outline')
    file=page.locator('[data-step^="p.spi-master."][data-step$=".file.0"]')
    file.locator('.stTitle').click()
    dock=page.locator('#studyDock')
    dock.get_by_text('定位本步').click()
    assert page.locator('#selectFile').input_value()=='0'
    dock.get_by_text('我已完成').click()
    assert len(st()['study']['marks'])==1 and not st()['ran']
    dock.get_by_text('下一步').click()
    page.locator('#studyDock [data-study^="locate:"][data-study$=".log"]').click()
    assert 'SWEEP PASS 1024' in page.locator('dialog .log').inner_text()
    page.keyboard.press('Escape')
    page.locator('#studyDock').get_by_text('我已完成').click()
    assert not st()['ran'] and 'spi-master' not in st()['done']
    if offline:
        assert '未检测到 XSim' in page.locator('#gate').inner_text()
        visit('wave')
        assert '改一拍' in page.locator('.runbar').inner_text()
        visit('study/outline')
        task=page.locator('[data-step="lab.fire"]')
        task.locator('xpath=ancestor::details').locator('summary').first.click()
        task.get_by_text('自记已读').click()
        assert 'fire' not in st()['predict']
        visit('study')
        click('edit')
        click('mode:live')
        click('enable')
        visit('study/outline')
        assert 'stDone' not in task.get_attribute('class')
    visit('study')
    click('edit')
    click('pause')
    assert not st()['study']['prefs']
    click('enable')
    assert len(st()['study']['marks'])>=2
    page.locator('[data-action=storage]').evaluate('b=>b.click()')
    with page.expect_download() as f:
        page.locator('[data-action=export]').click()
    backup=f.value.path().read_bytes()
    page.evaluate('k=>localStorage.removeItem(k)',STATE)
    page.reload()
    page.locator('#main[data-route="study"] h1').first.wait_for(timeout=20000)
    assert page.locator('#studyStart').count()==1,(page.url,st().get('study',{}).get('prefs'),errors)
    page.locator('[data-action=storage]').evaluate('b=>b.click()')
    page.locator('#restore').set_input_files({'name':'study.json','mimeType':'application/json','buffer':backup})
    page.locator('.stAgenda').wait_for()
    assert st()['study']['memory']['edge']['stage']==5 and st()['study']['lastWork']==8
    assert not st()['ran'] and 'fire' not in st()['predict']
    assert not errors and not posts,(errors,posts)
    context.close()
    print('PASS',width,'offline' if offline else 'live-capable',
          'daily budget, time jump, repair, 4 intervals, resume, backup, no fabricated credit or POST',flush=True)


if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome')
        for size in (390,1440,320):
            check(browser,size,size!=1440)
        browser.close()
