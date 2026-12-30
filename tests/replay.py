"""Use the live local simulator via the UI, without touching the student's profile."""
import json
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:38180/'
data = json.load(urlopen(BASE + 'api/library'))
projects = {x['id']: x for x in data['projects']}


def click(action):
    page.locator(f'[data-action="{action}"]').click()


def run(action, selector, expected):
    click(action)
    panel = page.locator(selector)
    panel.locator('.feedback').wait_for(timeout=610000)
    report = panel.inner_text()
    assert panel.locator('.right').count() and expected in report,report
    print('PASS',page.url.split('#')[1],action,expected,flush=True)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome')
    page = browser.new_page(viewport={'width':1280,'height':850})
    errors = []
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.set_viewport_size({'width':360,'height':800})
    page.goto(BASE+'#/project/traffic')
    run('run','#runStatus','PASS traffic')
    assert '通关条件' in page.locator('#gate').inner_text()
    click('jumpQuiz')
    assert page.locator('#quiz .answers button').first.evaluate('(el)=>document.activeElement===el')
    click('answer:'+str(projects['traffic']['quiz']['answer']))
    assert '实战已通关' in page.locator('#gate').inner_text()
    assert page.locator('[data-action=jumpQuiz],[data-action=jumpRun]').count()==0
    page.goto(BASE+'#/home')
    page.locator('#main[data-route=home] .projectCard').first.wait_for()
    assert page.locator('.projectCard').first.get_attribute('href')=='#/project/pwm'
    print('PASS simulator before quiz, focus and next recommendation',flush=True)
    page.set_viewport_size({'width':1280,'height':850})
    for id in ('pwm','systolic'):
        page.goto(BASE+'#/project/'+id)
        click('answer:'+str(projects[id]['quiz']['answer']))
        assert '通关条件' in page.locator('#gate').inner_text()
        run('fault','#runStatus','DETECTED '+id)
        assert '通关条件' in page.locator('#gate').inner_text()
        click('jumpRun')
        run('run','#runStatus','PASS '+id)
        assert page.locator('[data-action=jumpRun]').count()==0
        assert '已记录完成' in page.locator('#quiz .feedback').inner_text()
        page.reload()
        assert '实战已通关' in page.locator('#gate').inner_text()
    page.goto(BASE+'#/assertions/reset-guard')
    run('benchRun:normal','#benchOutput','PASS reset-guard')
    run('benchRun:fault','#benchOutput','DETECTED reset-guard')
    page.goto(BASE+'#/reorder/missing')
    run('benchRun:normal','#benchOutput','PASS missing')
    page.goto(BASE+'#/practice/reset-check')
    run('svRun:reset-check','#svResult','negative_control=detected')
    assert not errors, errors
    browser.close()
print('PASS browser to local simulator')
