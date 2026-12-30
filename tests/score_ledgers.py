"""Inspect every reference queue in the mobile view using archived input pins."""
from playwright.sync_api import sync_playwright
from scorecode_ui import PAGES, LAB, post, reference_queues, visit

with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='chrome')
 page=browser.new_page()
 page.set_default_timeout(20000)
 verify=[]
 for name in PAGES:
    visit(page,"http://127.0.0.1:38180",name,320)
    for mode in ('starter','solution'):
        sel='#scArchive' if mode=='starter' else '#scSolutionLog'
        body=post(page,'/archive',sel,dict(id=name,mode=mode))
        page.locator(f'#scResult[data-origin="{mode}"]').wait_for()
        assert body['log']==(LAB/'logs'/f'{name}.{mode}.log').read_text('utf-8')
        expected=reference_queues(body['log'])
        states=page.locator('#scResult').evaluate("""r=>[...r.querySelectorAll('[data-beat]')].map(b=>{
          b.click()
          const d=r.querySelector('#scDetail')
          const items=k=>[...d.querySelectorAll('[data-queue="'+k+'"] [data-item]')].map(t=>t.dataset.item)
          return [Number(d.dataset.n), items('before'), items('after'), d.querySelector('#scLedger p').innerText, document.body.scrollWidth-document.body.clientWidth]
        })""")
        assert len(states)==len(expected)==74
        for i,(n,b,a,note,overflow) in enumerate(states,1):
            assert n==i and expected[n]=={'before':b,'after':a} and overflow<=1, (name,mode,i,n,b,a,overflow)
            if n==28: assert '多余' in note, note
        print('PASS',name,mode,len(states),'reference queues',flush=True)
        verify.append(len(states))
 print('PASS',sum(verify),'ledger positions 320px')
 browser.close()
