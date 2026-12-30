"""Compare every visible pin count and evidence line against both actual XSim transcripts."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import sys,tempfile,threading,re

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server

SHOTS=ROOT/'output/playwright'
SHOTS.mkdir(parents=True,exist_ok=True)


def validate(a,size,ex):
    q=a.locator
    name=ex['id']
    a.goto(base+'#/practice/'+name)
    host=q('#configLab')
    q('#main[data-route="practice/'+name+'"] #configLab[data-state=ready]').wait_for()
    raw=[files[ex[key]].read_text(encoding='utf8').splitlines() for key in ('logKey','faultLogKey')]
    assert a.evaluate('document.body.scrollWidth<=innerWidth+1')
    q('#cfgRaw summary').click()
    q('#cfgDiff').click()
    expect(host).to_have_attribute('data-change','true')
    q('#cfgPin').click()
    expect(host).to_have_attribute('data-pin-delta','true')
    if name=='cfg-type':
        expect(q('.cfgBox').last).to_contain_text('没有 CFG_PIN')
    if name=='cfg-route':
        host.screenshot(path=SHOTS/f'config-{size}.png')
    for j in range(2):
        seen=[]
        for i in range(q('[data-cfg-event]').count()):
            q(f'[data-cfg-event="{i}"]').click()
            assert host.get_attribute('data-step')==str(i)
            assert host.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
            if name=='cfg-refresh' and i==6:
                expect(q('.cfgBox').last).to_contain_text('没有这次 CFG_GET')
            if i==1 and j==0:
                q('#cfgFixture').click()
                expect(q('#dialog')).to_contain_text('class lane_driver')
                a.keyboard.press('Escape')
            box=q('.cfgBox').nth(j)
            for s in q('#cfgRaw > div > div').nth(j).locator('code').all_text_contents():
                n,text=s.split('　')
                assert text==raw[j][int(n)-1]
                seen.append(text)
            for ch in (0,1):
                lane=box.locator(f'[data-channel="{ch}"]')
                pins=[re.fullmatch(r'CFG_PIN ns=(\d+) lane=\d data=(\w+) hits=\d+',r).groups()
                      for r in seen if r.startswith('CFG_PIN') and f'lane={ch}' in r]
                assert int(lane.get_attribute('data-count'))==len(pins)
                assert lane.locator('span').all_text_contents()==[byte.upper()+' '+ns+' ns' for ns,byte in pins]
        assert seen==[r for r in raw[j] if (r.startswith('CFG_') and not r.startswith('CFG_BEGIN')) or r.startswith('RESULT ')]
    q(f'[data-action="predict:{ex["answer"]}"]').click()
    for k in ('result','faultResult'):
        expect(q('#prediction .feedback pre')).to_contain_text(ex[k])
    print('PASS',size,name,'all events, pin history, both results and fixture',flush=True)


if __name__=='__main__':
    library,files=server.library()
    cases=[x for x in library['exercises'] if x['runner']=='configlab']
    assert len(cases)==4
    with tempfile.TemporaryDirectory() as tmp:
        srv=server.make_server(0,Path(tmp))
        base=f'http://127.0.0.1:{srv.server_port}/'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        errors=[]
        try:
            with sync_playwright() as pw:
                b=pw.chromium.launch(channel='chrome')
                for w in (320,1360):
                    a=b.new_page(viewport=dict(width=w,height=880))
                    a.set_default_timeout(6500)
                    a.on('pageerror',lambda e:errors.append(str(e)))
                    for ex in cases:
                        validate(a,w,ex)
                    a.goto(base+'#/source')
                    a.locator('[data-action="topic:1"]').click()
                    assert a.locator('.lessonrow[href*="uvm-config-"]').count()==4
                    a.close()
                for k in ('logKey','faultLogKey','fixtureKey'):
                    a=b.new_page()
                    def damage(route):
                        resp=route.fetch()
                        data=resp.json()
                        data['text']=data['text'].replace('data=a5','data=55') if k!='fixtureKey' else data['text']+'// wrong'
                        route.fulfill(response=resp,json=data)
                    a.route('**/api/text/'+cases[0][k],damage)
                    a.goto(base+'#/practice/cfg-route')
                    expect(a.locator('#configLab')).to_have_attribute('data-state','error')
                    a.close()
                assert not errors,errors
                print('PASS altered normal, fault and fixture rejected')
                b.close()
        finally:
            srv.shutdown()
            srv.server_close()
