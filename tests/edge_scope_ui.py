"""Check all four-bit input vectors, XSim archive linkage, and fail-closed display."""
from pathlib import Path
import json
from journey_ui import site, sync_playwright, expect, urlopen

ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=ROOT/'research/round27/edge'
SHOTS=ROOT/'output/playwright'


def run(browser,base,width):
    p=browser.new_page(viewport={'width':width,'height':780})
    p.set_default_timeout(10000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    q=p.locator
    p.goto(base+'#/lesson/edge')
    q('#edgeScope>summary').click()
    q('#edgeScope[data-state=ready]').wait_for()
    q('#esBody details>summary').click()
    lines=(EVIDENCE/'edge.log').read_text('utf8').splitlines()
    assert q('#esCode').text_content()==(EVIDENCE/'edge.sv').read_text('utf8')
    old='0110'
    vectors=range(16) if width==390 else (0,4,9,15)
    for number in vectors:
        bits=f'{number:04b}'
        for i,(a,b) in enumerate(zip(old,bits)):
            if a!=b:
                q(f'[data-action="edgeFlip:{i}"]').click()
        old=bits
        for k,d in enumerate(bits):
            q(f'[data-action="edgePick:{k}"]').first.click()
            q(f'#edgeScope[data-bits="{bits}"][data-step="{k+1}"]').wait_for()
            before=bits[k-1] if k else '0'
            ns=number*50+k*10+15
            assert q('#esNumbers b').all_text_contents()==[before,before,d]
            assert q('#esNumbers small').all_text_contents()==[f'{ns} ns',f'{ns} ns',f'{ns+1} ns']
            assert q('#esWitness').is_visible()==(bits!='0000' and d==before)
            assert q('#esZero').is_visible()==(bits=='0000')
            marker,line=q('#esRaw').text_content().splitlines()
            assert line==lines[int(marker.split()[-2])-1]
            assert line==f'SAMPLE bits={bits} step={k+1} edge_ns={ns} d={d} before={before} zero={before} after={d} read_ns={ns+1}'
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    q('[data-action=edgeReset]').click()
    q('[data-action="edgePick:2"]').first.click()
    q('#esWitness').click()
    expect(q('#edgeScope')).to_have_attribute('data-step','2')
    assert q('#edgeScope').get_attribute('data-bits')=='0110'
    expect(q('#edge .stepper')).to_contain_text('第 2 / 4 拍')
    q('[data-es-answer="1"]').click()
    expect(q('#esAnswer')).to_contain_text('还没有')
    q('[data-es-answer="0"]').click()
    expect(q('#esAnswer')).to_contain_text('判断正确')
    q('#esBody details>summary').click()
    q('[data-action="edgeFlip:2"]').click()
    expect(q('#esCaption')).to_contain_text('旧值 1')
    assert q('#esNumbers b').all_text_contents()==['1','1','0']
    SHOTS.mkdir(exist_ok=True,parents=True)
    q('#edgeScope').screenshot(path=SHOTS/f'edge-scope-{width}.png')
    assert not p.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1')).done.edge||false")
    assert not errors,errors
    p.close()
    print('PASS',width,len(vectors)*4,'samples, raw lines, witness, edits, no credit')


def corrupt(browser,base):
    keys=json.load(urlopen(base+'api/library'))['edgeScope']
    for kind in ['sv','log']:
        for damage in ['edit','absent','truncate']:
            p=browser.new_page()
            url=base+'api/text/'+keys[kind]
            def alter(route):
                if damage=='absent':
                    route.fulfill(status=404,json={'error':'missing'})
                    return
                doc=route.fetch().json()
                doc['text']=doc['text'][:-80] if damage=='truncate' else doc['text'].replace('q <= d','q <= ~d').replace('zero=0','zero=1')
                route.fulfill(json=doc)
            p.route(url,alter)
            p.goto(base+'#/lesson/edge')
            p.locator('#edgeScope>summary').click()
            p.locator('#edgeScope[data-state=error]').wait_for(timeout=8000)
            assert not p.locator('#esBody').is_visible()
            p.locator('[data-action="edgeFlip:2"]').click()
            expect(p.locator('#edge .fcNudge')).to_contain_text('已改对')
            p.unroute(url)
            p.reload()
            if not p.locator('#edgeScope').evaluate('e=>e.open'):
                p.locator('#edgeScope>summary').click()
            p.locator('#edgeScope[data-state=ready]').wait_for(timeout=8000)
            expect(p.locator('#edgeScope')).to_have_attribute('data-bits','0100')
            p.close()
    print('PASS 6 malformed source/log responses rejected, D retained, healthy reload')


if __name__=='__main__':
    with site() as base,sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        for width in (320,390,1440):
            run(browser,base,width)
        corrupt(browser,base)
        browser.close()
