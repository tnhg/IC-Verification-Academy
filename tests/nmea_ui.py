"""Compare 19 NMEA reports and a failed coverage control in a clean browser."""
from pathlib import Path
from playwright.sync_api import sync_playwright

base='http://127.0.0.1:38180/#/'
out=Path(__file__).resolve().parents[1]/'output/playwright'
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome')
    a=b.new_page()
    errors=[]
    a.on('pageerror',lambda e:errors.append(str(e)))
    a.set_default_timeout(7000)
    q=a.locator

    def reports():
        q('#seedPanel > summary').click()
        q('.seedBody[data-state=ready]').wait_for()
        for mode,count in enumerate([22,22,14,15]):
            q(f'[data-seed-mode="{mode}"]').click()
            assert f'{count} / 22' in q('.seedResult').inner_text()
            assert q('.emptyBin').count()==22-count
        q('#seedPanel details summary').click()
        assert 'ERROR: 7 coverage bins not hit' in q('.seedRaw').inner_text()
        q('[data-seed-mode="4"]').click()
        raw=set()
        extra=set()
        for seed in range(1,9):
            q(f'[data-seed-n="{seed}"]').click()
            columns=q('.seedRows > div:not(.seedHdr)').evaluate_all(
                '(rows)=>rows.map(r=>Array.from(r.querySelectorAll("b"),s=>Number(s.textContent)))')
            old,new=map(tuple,zip(*columns))
            assert len(old)==len(new)==22 and old[:4]==(241,253,234,272)
            assert sum(new[:4])==1000 and sum(new[7:14])==new[1]
            raw.add(old)
            extra.add(new)
            assert q('.seedRaw pre').count()==2
            assert q('body').evaluate('b=>b.scrollWidth<=b.clientWidth+2')
        assert len(raw)==1 and len(extra)==8
        q('#seedPanel details summary').click()

    for width in (1380,360,320):
        a.set_viewport_size(dict(width=width,height=875))
        a.goto(base+'project/nmea')
        q('#holdLab[data-state=ready]').wait_for()
        q('#holdDiff').click()
        q('#holdLab[data-tick="5"][data-fault=mismatch]').wait_for()
        q('#holdLab').screenshot(path=out/f'hold-live-{width}.png')
        q('#holdNext').click()
        assert q('#holdLab').get_attribute('data-fault')=='stopped'
        q('[data-hold-mode=queue]').click()
        q('#holdScene').select_option('8')
        assert 'D4' in q('#holdBefore').inner_text().upper()
        assert 'E5' in q('#holdAfter').inner_text().upper()
        q('#holdScene').select_option('22')
        assert '88' in q('#holdBefore').inner_text()
        assert '88' not in q('#holdAfter').inner_text()
        reports()
        q('#seedPanel').screenshot(path=out/f'seed-live-{width}.png')
        a.goto(base+'lesson/job-seed-evidence')
        q('#main[data-route="lesson/job-seed-evidence"] #quiz').wait_for()
        reports()
        print('PASS NMEA at',width,'px: reset, hold assertion, simultaneous write/abort, 19 reports and 1 coverage rejection',flush=True)
    a.goto(base+'debug/nmea')
    q('[data-action="evidence:3"]').click()
    q('#finding .right').wait_for()
    assert not errors, errors
    b.close()
    print('PASS NMEA first error and all eight seed comparisons')
