"""Reader regression. Test real browser navigation, with no jobs and no writes to the OS clipboard.

    python tests/reader_ui.py
    python tests/reader_ui.py 38180
"""
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
SHOTS=ROOT/'output/playwright' if Path(__file__).parent.name=='tests' else Path(__file__).parent/'shots'
KEY='ic-academy.v1'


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


def reader(browser,base,db,width):
    books={l['id']:l for ch in db['chapters'] for l in ch['lessons']}
    books.update((l['id'],l) for l in db['source']+db['jobs']['lessons'])
    entries=db['anchors']
    glossary={t[0]:t for t in db['terms']}
    early=db['chapters'][0]['lessons'][:21]+db['chapters'][1]['lessons'][:8]
    early+=db['chapters'][2]['lessons'][:3]+db['source'][:2]
    assert len(early)==34 and {x['id'] for x in early}<=entries.keys()
    errors=[]
    p=browser.new_page(viewport={'width':width,'height':750 if width<400 else 900})
    p.set_default_timeout(7500)
    p.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
      value: {writeText:async s=>{window.copied=s}},configurable:true})""")
    def block_jobs(route):
        if route.request.method!='GET':
            errors.append(route.request.url)
            route.abort()
        else:
            route.continue_()
    p.route('**/api/**',block_jobs)
    p.on('pageerror',lambda ex:errors.append(str(ex)))
    q=p.locator

    def day(n):
        p.clock.set_fixed_time(datetime.fromisoformat(f'2026-12-{n:02}T12:00:00+08:00'))
    def state():
        return json.loads(p.evaluate('k=>localStorage.getItem(k)',KEY))
    def fit():
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,p.url)
    def shot(key):
        p.screenshot(path=SHOTS/f'reader-{key}-{width}.png')
    def loaded(path):
        p.wait_for_url(base+'#/'+path)
        parent='/'.join(path.split('/')[:2])
        q(f'#main[data-route="{parent}"] h1').first.wait_for()
        if parent.startswith('lesson/'):
            q('#rdToNote').wait_for()
        fit()
    def visit(path):
        p.goto(base+'#/'+path)
        loaded(path)
    def search(phrase):
        q('[data-action=search]').first.click()
        q('#query').fill(phrase)
    def close():
        q('#dialog [data-action=close]').first.click()
        q('#dialog').wait_for(state='hidden')
    def texts(x):
        assert q('.article p[data-section]').all_text_contents()==[b['text'] for b in x['body']],x['id']
        if x.get('code'):
            assert q('.article .snippet pre').first.text_content()==x['code'],x['id']
            q('.article .snippet [data-action=copy]').first.click()
            assert p.evaluate('window.copied')==x['code'],x['id']
    def word(key,head):
        k=next(i for i,h in enumerate(entries[key]) if h['term']==head)
        return q(f'.rdWord[data-meaning="{k}"]').first
    def visible(section):
        expect(q(f'.article [data-section="{section}"]').first).to_be_in_viewport(timeout=5000)
    def scan():
        seen=0
        for x in early:
            key=x['id']
            visit('lesson/'+key)
            texts(x)
            a=entries[key]
            buttons=q('.article [data-meaning]')
            assert {int(b.get_attribute('data-meaning')) for b in buttons.all()}==set(range(len(a))),key
            assert buttons.count()==sum(len(d['match']) for d in a),key
            # Click every annotated location, including both halves of the FIFO request pair.
            to_check=buttons.all()
            for b in to_check:
                k=int(b.get_attribute('data-meaning'))
                d=a[k]
                s=b.text_content()
                assert s in d['match']
                part=b.evaluate('e=>e.closest("[data-section]").dataset.section')
                if d['scope']=='code':
                    assert part=='code'
                else:
                    assert x['body'][int(part)]['text'].find(s)>=0
                b.click()
                dialog=q('#rdDefinition')
                dialog.wait_for()
                assert dialog.locator('h2').inner_text()==d['term']
                assert dialog.locator('h3').inner_text()==glossary[d['term']][1]
                assert dialog.locator('.rdExample code').text_content()==s
                assert dialog.locator('.rdExample p').text_content()==d['tip']
                assert dialog.locator('.rdMore').get_attribute('href')==f'#/lesson/{d["to"]}/peek/{key}/{part}'
                assert dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+2'),(key,s)
                if key=='reset' and d['term']=='negedge':
                    shot('word')
                dialog.locator('[data-action=close]').click()
                expect(b).to_be_focused()
                seen+=1
            q('#rdShow').click()
            assert not buttons.count()
            texts(x)
            q('#rdShow').click()
            assert buttons.count()==sum(len(d['match']) for d in a)
            fit()
        assert not any(state()[k] for k in ('done','ran','predict','works','checks','diagnosed'))
        print('PASS',width,len(early),'lessons,',seen,'word dialogs, unchanged text and clipboard payload',flush=True)
    day(23)
    def bookmark():
        return state()['reader']['notes']
    def check_reader():
        visit('lesson/reset')
        q('#note').fill('原始笔记 <待检查>')
        b=word('reset','<=')
        b.click()
        q('#rdSaveWord').click()
        assert q('#rdSaveWord').is_disabled()
        assert bookmark()['reset']['part']=='code',bookmark()
        text=q('#note').input_value()
        assert text.startswith('原始笔记 <待检查>') and '非阻塞赋值' in text
        q('#rdDefinition .rdMore').click()
        loaded('lesson/nba/peek/reset/code')
        assert state()['last']=='reset'
        assert q('.rdReturn').get_attribute('href')=='#/lesson/reset/at/code'
        word('nba','posedge').click()
        q('#rdDefinition .rdMore').click()
        loaded('lesson/edge/peek/reset/code')
        assert state()['last']=='reset'
        q('.rdReturn').click()
        loaded('lesson/reset/at/code')
        visible('code')
        word('reset','<=').press('Enter')
        assert q('#rdSaveWord').is_disabled()
        p.keyboard.press('Escape')
        q('#dialog').wait_for(state='hidden')
        assert q('#note').input_value()==text
        visit('home')
        assert q('.rdResume').get_attribute('href')=='#/lesson/reset/at/code'
        q('.rdResume').click()
        loaded('lesson/reset/at/code')
        visible('code')
        for phrase,name in [('posedge','posedge'),('negedge','negedge'),('rst_n','rst_n / reset_n'),
                            ('<=','<='),('!==','!=='),('!=','!='),('!','!'),('下降沿','negedge')]:
            search(phrase)
            assert q('#matches .term h3').first.inner_text()==name,phrase
            close()
        search('非阻塞赋值')
        q('#matches a[href^="#/lesson/nba/peek/reset/"]').first.click()
        q('#main[data-route="lesson/nba"] .rdReturn').wait_for()
        assert state()['last']=='reset'
        q('.rdReturn').click()
        loaded('lesson/reset/at/code')
        visible('code')
        q('#rdShow').click()
        p.reload()
        q('#rdShow[aria-pressed=false]').wait_for()
        assert q('.rdWord').count()==0
        texts(books['reset'])
        q('#rdShow').click()
        assert q('.rdWord').count()>=3
        print('PASS',width,'term lookup, nested supplementary reading, keyboard and word notes',flush=True)

    def check_notes():
        for k,widget,tick in [('vending-buttons','vending',21),('manchester-pairs','manchester',2),
                              ('cache-lines','cachewb',15)]:
            if widget!='cachewb' and width!=320:
                continue
            visit('lesson/'+k)
            ready=f'#{widget}Lab[data-state=ready]'
            q(ready).wait_for()
            q('#'+widget+'Diff').click()
            active=ready+f'[data-tick="{tick}"][data-mode=fault]'
            q(active).wait_for()
            q('#'+widget+'Explain').evaluate('e=>e.scrollIntoView({block:"center"})')
            expect(q(active)).to_be_in_viewport()
            q('#rdToNote').click()
            expect(q('#note')).to_be_focused()
            phrase='待核紫藤'+widget
            draft=phrase+' <请对照第 '+str(tick)+' 拍>'
            q('#note').fill(draft)
            assert bookmark()[k]['part']=='work',bookmark()[k]
            assert bookmark()[k]['play']==dict(id=widget,tick=tick,mode='fault')
            visit('home')
            assert q('.rdResume').get_attribute('href')==f'#/lesson/{k}/at/work'
            q('.rdResume').click()
            loaded(f'lesson/{k}/at/work')
            q(active).wait_for()
            expect(q(active)).to_be_in_viewport()
            search(phrase)
            assert q('.rdHit').count()==1 and draft in q('.rdHit').inner_text()
            q('.rdHit').click()
            loaded(f'lesson/{k}/note')
            expect(q('#note')).to_be_focused()
            assert q('#note').input_value()==draft
            assert str(tick) in q('#rdNoteMark').inner_text()
            q('#rdNoteMark').click()
            expect(q(active)).to_be_in_viewport()
            fit()
            visit('review/notes')
            q(f'.lessonrow[href="#/lesson/{k}/note"]').click()
            loaded(f'lesson/{k}/note')
            expect(q('#note')).to_be_focused()
            q(active).wait_for()
            if widget=='cachewb':
                shot('notes')
        print('PASS',width,'replay anchors, note search and return',flush=True)

    def check_recall():
        visit('lesson/edge')
        q(f'#quiz [data-action="answer:{books["edge"]["quiz"]["answer"]}"]').click()
        visit('lesson/reset/at/code')
        visible('code')
        day(30)
        visit('study/review/edge')
        q('[data-recall=edge]').wait_for()
        right=db['revisit']['edge']['answer']
        wrong=(right+1)%3
        q(f'[data-study="answer:edge:{wrong}"]').click()
        q('.stFeedback[data-correct=false] a[href="#/lesson/edge/recall"]').click()
        loaded('lesson/edge/recall')
        assert state()['last']=='reset'
        assert q('.rdReturn').get_attribute('href')=='#/study/review/edge'
        assert state()['study']['memory']['edge']['pending']
        shot('recall')
        q('.rdReturn').click()
        loaded('study/review/edge')
        assert q('[data-recall=edge] h2').inner_text()==db['revisit']['edge']['q']
        q(f'[data-study="answer:edge:{right}"]').click()
        q('.stFeedback[data-correct=true]').wait_for()
        assert not state()['study']['memory']['edge']['pending']
        visit('home')
        assert q('.rdResume').get_attribute('href')=='#/lesson/reset/at/code'
        assert set(state()['done'])=={'edge'} and not state()['ran']
        print('PASS',width,'missed transfer, source, retry and return after seven days',flush=True)

    def check_import():
        q('[data-action=theme]').first.click()
        q('html.dark').wait_for()
        visit('lesson/reset')
        word('reset','negedge').click()
        fit()
        shot('dark')
        close()
        visit('home')
        q('[data-action=storage]').evaluate('b=>b.click()')
        with p.expect_download() as download:
            q('[data-action=export]').click()
        saved=json.loads(download.value.path().read_text(encoding='utf-8-sig'))
        rd=saved['data']['reader']
        rd['notes']['reset']['version']='outdated reader title'
        rd['notes']['bogus']=rd['notes']['cache-lines']
        rd['points']['cache-lines']['play']['tick']=812
        # The six streams stop at different ticks. Only the lesson's actual widget can be restored.
        def point(key,widget,mode,tick):
            return dict(part='work',version=books[key]['title'],play=dict(id=widget,tick=tick,mode=mode))
        edges=[
            ('cache-victim','cachewb','fault',17), ('sv-mask-expand','cachewb','normal',39),
            ('manchester-pairs','manchester','fault',5), ('manchester-phase','manchester','normal',29),
            ('vending-buttons','vending','fault',22), ('vending-sale','vending','normal',25)]
        for key,widget,mode,tick in edges:
            rd['points'][key]=point(key,widget,mode,tick)
            rd['notes'][key]=point(key,widget,mode,tick+1)
            saved['data']['notes'][key]='保留原文，丢弃无效轨迹'
        rd['points']['sv-enable-delay']=point('sv-enable-delay','manchester','bogus',1)
        rd['points']['edge']=point('edge','cachewb','normal',1)
        rd['notes']['sv-enable-delay']=point('sv-enable-delay','cachewb','fault',15)
        saved['data']['notes']['sv-enable-delay']='其他控件的记录'
        p.evaluate('k=>localStorage.removeItem(k)',KEY)
        p.reload()
        loaded('home')
        q('[data-action=storage]').evaluate('b=>b.click()')
        q('#restore').set_input_files(dict(name='reader.json',mimeType='application/json',
                                            buffer=json.dumps(saved).encode()))
        p.get_by_text('已合并学习记录').first.wait_for()
        data=state()
        assert data['notes']['reset'].startswith('原始笔记')
        assert 'reset' not in data['reader']['notes']
        assert 'bogus' not in data['reader']['notes']
        assert not data['reader']['points']['cache-lines'].get('play')
        for key,widget,mode,tick in edges:
            assert data['reader']['points'][key]==point(key,widget,mode,tick)
            assert not data['reader']['notes'][key].get('play'),key
            assert data['notes'][key]=='保留原文，丢弃无效轨迹'
        assert not data['reader']['points']['edge'].get('play')
        assert not data['reader']['points']['sv-enable-delay'].get('play')
        assert not data['reader']['notes']['sv-enable-delay'].get('play')
        visit('lesson/cache-victim/note')
        expect(q('#note')).to_be_focused()
        assert '第 18 拍' not in q('#rdNoteMark').inner_text()
        q('#rdNoteMark').click()
        q('#cachewbLab[data-tick="0"][data-mode=normal]').wait_for()
        visit('lesson/cache-victim/at/work')
        q('#cachewbLab[data-tick="17"][data-mode=fault]').wait_for()
        visit('lesson/cache-lines/note')
        expect(q('#note')).to_be_focused()
        q('#cachewbLab[data-tick="15"][data-mode=fault]').wait_for()
        assert not state()['ran']
        print('PASS',width,'backup, stale note bookmark and invalid replay tick',flush=True)

    if width==320:
        scan()
    check_reader()
    check_notes()
    check_recall()
    if width==320:
        check_import()
    assert not errors,errors
    p.context.close()


if __name__=='__main__':
    SHOTS.mkdir(parents=True,exist_ok=True)
    with serve() as base,sync_playwright() as pw:
        with urlopen(base+'api/library',timeout=20) as response:
            db=json.load(response)
        browser=pw.chromium.launch(channel='chrome')
        for width in (360,320,1440):
            reader(browser,base,db,width)
        browser.close()
