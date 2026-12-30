"""Verify the three archived UVM timelines in a disposable Chrome profile."""
import json
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ORIGIN = 'http://127.0.0.1:38180/'
ROOT = Path(__file__).resolve().parents[1] / 'labs/seqflow'
# Expected event times, first differing step, fault branch, report line and ID.
CASES = {
    'seq-arb': ([1, 2, 10, 11, 12], 2, 74, 84, 'ARB_ORDER'),
    'seq-done': ([10, 15, 25, 35, 40], 0, 60, 99, 'EARLY_DONE'),
    'seq-id': ([0, 1, 5, 8, 8], 2, 31, 95, 'RESPONSE_ID'),
}


def visit(page, name):
    page.goto(ORIGIN + '#/practice/' + name)
    page.locator(f'#main[data-route="practice/{name}"] #sequenceLab[data-state=ready]').wait_for()
    page.locator('#predictCode > div').last.wait_for()


def check_layout(page):
    assert page.locator('body').evaluate('b => b.scrollWidth <= b.clientWidth + 1')
    assert page.locator('#sequenceLab').evaluate("""host => [host,...host.querySelectorAll('*')]
        .every(el => !el.clientWidth || el.scrollWidth <= el.clientWidth + 1)""")


def check_source(page, line):
    button = page.locator('#sequenceSource')
    assert button.get_attribute('data-line') == str(line)
    button.click()
    lit = page.locator('#predictCode [data-sq-lit]')
    assert lit.locator('i').inner_text() == str(line)
    assert lit.evaluate("""line => {
        const r = line.getBoundingClientRect(), area = line.parentElement.getBoundingClientRect()
        return r.top >= area.top && r.bottom <= area.bottom && r.top >= 75 && r.bottom <= innerHeight
    }""")


def exercise(page, name, width):
    times, diff, branch, report, error = CASES[name]
    archives = [(ROOT / 'logs' / (name + suffix)).read_text(encoding='utf-8').splitlines()
                for suffix in ('.log', '-fault.log')]
    page.set_viewport_size({'width': width, 'height': 860})
    visit(page, name)
    host = page.locator('#sequenceLab')
    assert host.get_attribute('data-step') == '-1'
    assert host.locator('pre, .sqPanel, [data-sq-step]').count() == 0
    check_layout(page)
    host.locator('#sequenceReveal').click()
    assert host.locator('#sequencePrev').is_disabled()
    assert host.get_attribute('data-mode') == 'normal'
    assert host.locator('[data-sq-step] b').all_text_contents() == [f'{t} ns' for t in times]
    host.locator('#sequenceNext').click()
    assert host.get_attribute('data-step') == '1'
    host.locator('#sequencePrev').click()
    host.locator('[data-sq-mode=fault]').click()
    assert host.locator('.sqTag').count() == 1
    assert host.locator('[data-sq-mode=fault]').get_attribute('aria-pressed') == 'true'
    host.locator('#sequenceDiff').click()
    assert host.get_attribute('data-mode') == 'both'
    assert host.get_attribute('data-step') == str(diff)
    assert host.locator('.sqDelta').count() > 0
    check_source(page, branch)
    seen = [set(), set()]
    for step, ns in enumerate(times):
        host.locator(f'[data-sq-step="{step}"]').click()
        assert host.get_attribute('data-time') == str(ns)
        assert host.locator('[aria-current=step]').get_attribute('data-sq-step') == str(step)
        assert host.locator('details').count() == 2
        for group in range(2):
            details = host.locator('details').nth(group)
            details.locator('summary').click()
            for row in details.locator('pre').inner_text().splitlines():
                number, content = row.split('  ', 1)
                assert archives[group][int(number)-1] == content
                seen[group].add(int(number))
        if name == 'seq-id' and step == 3:
            # Both reads occur at 8 ns. Preserve their original order.
            panel = host.locator('.sqPanel').first
            assert panel.locator('.sqEvents b').all_text_contents() == ['SEND', 'READ', 'READ']
            assert panel.locator('.sqEvents strong').all_text_contents()[-2:] == [
                '编号 11 · 0xA1', '编号 22 · 0xA2']
        if name == 'seq-done' and step in (1, 2, 3):
            assert not host.locator('.sqDelta').count()
        check_layout(page)
    for group, rows in enumerate(archives):
        events = ('POLICY ', 'REQUEST ', 'GRANT ', 'TAKE ', 'DRIVE ', 'ACCEPT ', 'STALL ',
                  'RETURN ', 'SEND ', 'READ ', 'RESULT ', 'UVM_ERROR ', '$finish called')
        assert seen[group] == {n for n, row in enumerate(rows, 1) if row.startswith(events)}
    assert error in host.locator('.sqEvents').last.inner_text()
    assert host.locator('.sqReport b').all_text_contents() == [f'{times[diff]} ns', f'{times[-1]} ns']
    assert host.locator('#sequenceNext').is_disabled()
    check_source(page, report)
    for key, expected in [('Home', 0), ('ArrowRight', 1), ('End', 4), ('ArrowLeft', 3)]:
        host.locator('[aria-current=step]').press(key)
        assert host.get_attribute('data-step') == str(expected)
    host.locator('#sequenceHide').click()
    assert host.get_attribute('data-step') == '-1'
    assert not page.locator('[data-sq-lit], #sequenceLab pre').count()
    print('PASS', name, width, 'timeline, archive, source, keyboard, collapse', flush=True)


def main():
    with urlopen(ORIGIN + 'api/library', timeout=15) as response:
        db = json.load(response)
    cases = {ex['id']: ex for ex in db['exercises'] if ex.get('runner') == 'seqflow'}
    assert set(cases) == set(CASES)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        page = browser.new_page()
        page.set_default_timeout(14000)
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        for width in (1360, 351):
            if width == 351:
                page.locator('[data-action=theme]').click()
            for name in CASES:
                exercise(page, name, width)
        # A transport failure can retry the same read. A damaged archive must be rejected.
        url = ORIGIN + 'api/text/' + cases['seq-id']['faultLogKey']
        page.route(url, lambda route: route.abort(), times=1)
        page.reload()
        page.locator('#sequenceLab[data-state=ready] #sequenceReveal').wait_for()
        print('PASS interrupted trace retrieval recovered on retry')
        page.route(url, lambda route: route.fulfill(json={'text': 'CASE seq-id NEGATIVE_CONTROL\n'}))
        page.reload()
        page.locator('#sequenceLab[data-state=error] [role=alert]').wait_for()
        assert not page.locator('#sequenceReveal').count()
        page.unroute(url)
        page.reload()
        page.locator('#sequenceLab[data-state=ready] #sequenceReveal').wait_for()
        assert not errors, errors
        browser.close()
    print('PASS damaged evidence rejected and fresh reload recovered')


if __name__ == '__main__':
    main()
