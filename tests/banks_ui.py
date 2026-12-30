"""Validate every short replay choice against the pre-edge bus and an independent arbiter."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from memuvm_ui import service, get

BASE=Path(__file__).resolve().parents[1]/'labs/banks/logs'
ROUTES=['project/banks','lesson/banks-contend','lesson/banks-response']


def model(log):
    priority=[0]*4
    frames=[]
    for num,line in enumerate(log.splitlines(),1):
        if not line.startswith('TRACE '):
            continue
        f=dict(pair.split('=') for pair in line.split()[1:])
        assert int(f['tick'])==len(frames)
        occupied=int(f['rv'],2)&~int(f['rr'],2)
        candidates=int(f['valid'],2)&~occupied
        winners=0
        if f['rst_n']=='0':
            priority=[0]*4
        else:
            for bank in range(4):
                start=priority[bank]
                for offset in range(4):
                    c=(start+offset)%4
                    if candidates&(1<<c) and (int(f['addr'],16)>>(8*c))&3==bank:
                        winners|=1<<c
                        priority[bank]=(c+1)%4
                        break
        assert int(f['expect'],2)==winners
        frames.append((num,winners,f['grant']))
    return frames


def load(page,base,slug,corrupt=False):
    url=base+'/#/'+slug
    if page.url==url:
        page.reload()
    else:
        page.goto(url)
    page.locator(f'#main[data-route="{slug}"]').wait_for()
    page.locator('#banksLab[data-state='+('error' if corrupt else 'ready')+']').wait_for(timeout=12000)


def check(page,base,route,data,width):
    page.set_viewport_size({'width':width,'height':935})
    load(page,base,route)
    def item(s):return page.locator('#banks'+s)
    item('Race').click()
    item('Practice > summary').click()
    expect(item('Compare')).to_be_hidden()
    item('Pick1').click()
    item('Check').click()
    expect(item('Result')).to_contain_text('再看')
    item('Pick3').click()
    item('Check').click()
    expect(item('Result')).to_contain_text('正确')
    item('Diff').click()
    expect(item('Compare')).to_be_hidden()
    item('Pick0').click()
    item('Pick1').click()
    item('Check').click()
    expect(item('Result')).to_contain_text('再看')
    expect(item('Halt')).to_be_visible()
    expect(item('Next')).to_be_disabled()
    assert item('Meters').text_content()==''
    item('Source > summary').click()
    expect(item('Raw')).to_contain_text('BANKS_SLOT tick=5 C0')
    item('Report > summary').click()
    report=item('Errors').inner_text()
    assert '60.00ns' in report and '[70000]' in report and 'AST_ONE_OUTSTANDING client 2' in report
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    for group,records in zip(('Normal','Fault'),data):
        item(group).click()
        for tick,(num,expected,actual) in enumerate(records):
            result=item('Lab').evaluate(r"""(lab,tick)=>{
              const el=s=>lab.querySelector('#banks'+s), r=el('Range')
              const visible=s=>el(s).getClientRects().length>0
              let passed=[]
              for(let mask=0;mask<16;mask++){
                r.value=tick
                r.dispatchEvent(new Event('input',{bubbles:true}))
                if(visible('Compare')||visible('Halt')||visible('Source')||
                    el('Ports').querySelector('td:last-child span').getClientRects().length)throw Error('leaked answer')
                for(let i=0;i<4;i++)if(mask&(1<<i))el('Pick'+i).click()
                el('Check').click()
                if(!visible('Compare'))throw Error('missing result')
                if(el('Result').textContent.startsWith('正确'))passed.push(mask)
              }
              return [passed,el('Expected').textContent,el('Actual').textContent,el('Raw').textContent.split(' ')[0],
                      el('Ports').innerText,document.documentElement.scrollWidth-window.innerWidth]
            }""",tick)
            assert result[:4]==[[expected],format(expected,'04b'),actual,str(num)],(tick,result)
            assert result[-1]<=1,(tick,result[-1])
            if group=='Normal':
                for t,words in {5:('A0','暂存'),7:('A0','E4'),8:('A0','取走'),9:('B1','F0'),12:('F0',)}.items():
                    if t==tick:assert all(w in result[4] for w in words),result[4]
    item('Practice > summary').click()
    item('Reuse').click()
    expect(item('Lab')).to_have_attribute('data-tick','8')
    expect(item('Next')).to_be_enabled()
    item('Next').click()
    expect(item('Ports')).to_contain_text('B1')
    print('PASS',route,width,'px, 19 frames x 16 answers, sample points, stall and reset',flush=True)

def main():
    with service(None) as base, sync_playwright() as pw:
        library=get(base+'/api/library')
        project,=[p for p in library['projects'] if p['id']=='banks']
        keys={f['path']:f['key'] for f in project['files']}
        names=['banks.log','banks.fault.log','T4.fault.log']
        urls=[base+'/api/text/'+k for k in (project['logKey'],keys['logs/'+names[1]],keys['logs/'+names[2]])]
        logs=[(BASE/name).read_text('utf8') for name in names]
        assert [get(u)['text'] for u in urls]==logs
        data=list(map(model,logs[:2]))
        assert list(map(len,data))==[13,6]
        errors=[]
        browser=pw.chromium.launch(channel='chrome')
        page=browser.new_page()
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:errors.append(r.url) if r.method=='POST' else None)
        for route,width in zip(ROUTES,[1440,390,320]):
            check(page,base,route,data,width)
        for i,body in [(0,logs[1]),(1,logs[0]),(2,''),(0,logs[0].replace('expect=1010','expect=0110')),
                       (1,logs[1].replace('grant=0011','grant=0010')),
                       (2,logs[2].replace('client 2','client 0'))]:
            assert logs[i]!=body
            page.route(urls[i],lambda r:r.fulfill(json={'text':body}),times=1)
            load(page,base,ROUTES[0],True)
            expect(page.locator('#banksLab [role=alert]')).to_be_visible()
            assert page.locator('#banksLab button').count()==0
        load(page,base,ROUTES[0])
        assert not errors,errors
        browser.close()
        print('PASS six corruptions rejected, restored, zero post requests')


if __name__=='__main__':
    main()
