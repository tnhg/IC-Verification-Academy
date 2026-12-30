"""Verify all disclosed mutation records and directed monitor playback."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright

base='http://127.0.0.1:38180/#/'
out=Path(__file__).resolve().parents[1]/'output/playwright'
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome')
    a=b.new_page()
    a.set_default_timeout(7000)
    errors=[]
    a.on('pageerror',lambda e:errors.append(str(e)))
    q=a.locator
    for width in [1440,360,320]:
        a.set_viewport_size(dict(width=width,height=875))
        a.goto(base+'lesson/ttt-bits')
        q('#tttLab[data-state=ready]').wait_for()
        a.goto(base+'project/ttt')
        q('#main[data-route="project/ttt"] #tttLab[data-state=ready]').wait_for()
        q('#tttScene').select_option('34')
        q('#tttQuiz summary').click()
        q('[data-ttt-guess=move]').click()
        assert q('#tttFeedback').get_attribute('data-result')=='retry'
        q('[data-ttt-guess=reject]').click()
        q('#tttCheck').click()
        assert q('#tttLab').get_attribute('data-step')=='35'
        q('#tttDiff').click()
        assert q('#tttLab').get_attribute('data-step')=='48' and q('.tbWrong').count()==3
        q('#tttLab').screenshot(path=out/f'ttt-live-{width}.png')
        q('#mutationPanel summary').click()
        q('.muContent[data-state=ready]').wait_for()
        assert not q('.muResults').is_visible()
        q('[data-mut-guess="9"]').click()
        assert '6/9' in q('#muFeedback').inner_text()
        q('[data-mut-guess="6"]').click()
        assert '正确' in q('#muFeedback').inner_text()
        assert q('.muZero').count()==3
        for idx in range(9):
            row=q(f'[data-mut="{idx}"]')
            row.click()
            values=[int(r) for r in row.locator('b').all_text_contents()]
            reports=q('.muDetail pre').all_text_contents()
            assert [int(re.search(r'checks, (\d+) mismatches',s)[1]) for s in reports]==values
            assert all(('mismatch on pos' in s)==bool(n) for n,s in zip(values,reports))
            assert q('body').evaluate('(b)=>b.scrollWidth<=b.clientWidth+2'),(width,idx)
        q('[data-mut="7"]').click()
        assert '980000' in q('.muDetail').inner_text()
        q('#mutationPanel').screenshot(path=out/f'mutations-{width}.png')
        a.goto(base+'lesson/ttt-monitor')
        q('#main[data-route="lesson/ttt-monitor"] #tttLab[data-state=ready]').wait_for()
        print('PASS',width,'px, both lessons, 48th event, 3 fields, 9 variants and 18 reports',flush=True)
    a.goto(base+'debug/ttt')
    q('[data-action="evidence:3"]').click()
    q('#finding .right').wait_for()
    a.goto(base+'runs')
    q('[data-action="batchPreset:core"]').click()
    assert q('[data-job="ttt"]').is_checked()
    assert not errors, errors
    b.close()
    print('PASS failure drill and UVM batch selection')
