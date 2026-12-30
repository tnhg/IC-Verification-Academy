"""Check the dual-simulator review against the original log without starting simulation."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import json
import re
import tempfile
from threading import Thread
import sys

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server


def reference():
    raw=(ROOT/'labs/cdcbus/logs/upstream.log').read_text('utf8')
    groups=defaultdict(list)
    pattern=r'^\$ (\./obj_dir/sim_v|vvp sim_iv) \+MODE=([34]) \+SEED=([1-9]|1[0-2])\n(.*?)^EXIT (\d+)$'
    for block in re.finditer(pattern,raw,re.M|re.S):
        tool,mode,seed,body,rc=block.groups()
        header=raw.count('\n',0,block.start())+1
        notes=block.group().splitlines()
        idx,= [i for i,s in enumerate(notes) if s.startswith('CDC_RESULT: ')]
        trace=[(header+i,s) for i,s in enumerate(notes) if i in (0,idx,len(notes)-1)
               or s.startswith('PHANTOM read #401:') or s.startswith('LOSS/DUP ') and 'LOSS/DUP ' not in '\n'.join(notes[:i])]
        assert rc=='0'
        result=notes[idx].split()
        assert result[2:4]==['mode='+mode,'seed='+seed]
        fail=result[1]=='FAIL'
        if fail:
            assert mode=='4' and 'PHANTOM read #401:' in body
            assert result[-1].startswith('errors=') and int(result[-1].split('=')[1])>0
        else:
            assert result[1]=='PASS' and result[-1]=='transfers=400'
        groups[int(seed),int(tool.startswith('vvp')),int(mode)].append((fail,fail and 'LOSS/DUP ' not in body,trace))
    assert len(groups)==48 and all(len(v)==5 for v in groups.values())
    assert all(len({(a,b,tuple(t for _,t in trace)) for a,b,trace in v})==1 for v in groups.values())
    ids=set(range(1,13))
    caught=[{s for s in ids if groups[s,j,4][0][0]} for j in range(2)]
    tail={s for s in ids if any(groups[s,j,4][0][1] for j in range(2))}
    left,right=caught
    assert ids-left=={4,8} and ids-right=={1,3} and tail=={2}
    for size in range(13):
        choices=[sum(1<<(s-1) for s in c) for c in combinations(ids,size)
                 if set(c)&(left-right) and set(c)&(right-left) and set(c)&left&right&tail]
        if choices:break
    assert len(choices)==4 and size==3
    print('PASS 240 records, 48 configurations, only V',sorted(left-right),'only I',sorted(right-left),'tail-only',sorted(tail))
    return groups,choices


def run():
    groups,choices=reference()
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        srv=server.make_server(0,Path(d))
        thread=Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        url=f'http://127.0.0.1:{srv.server_port}/#/lesson/job-cdc-tools'
        browser=pw.chromium.launch(channel='chrome')
        try:
            for width in (320,390,1440):
                errors=[]
                p=browser.new_page(viewport={'width':width,'height':850},has_touch=width<800)
                p.set_default_timeout(9000)
                p.on('pageerror',lambda err:errors.append(str(err)))
                def reads(route):
                    assert route.request.method=='GET'
                    route.continue_()
                p.route('**/api/**',reads)
                q=p.locator
                p.goto(url)
                q('#cdcReview[data-state=ready]').wait_for()
                assert q('.cxGrid button').evaluate_all('''cards=>cards.length===12&&cards.every(b=>{
                    const [a,c,d]=[...b.children].map(x=>x.getBoundingClientRect())
                    return a.bottom<=c.top && c.bottom<=d.top && b.scrollWidth<=b.clientWidth+1
                })''')
                if width==1440:
                    result=p.evaluate("""()=>{
                        const $=s=>document.querySelector(s), winners=[]
                        let old=0
                        for(let n=0;n<4096;n++){
                          const mask=n^(n>>1)
                          if(n){
                            const bit=Math.log2(old^mask)+1
                            $('[data-cx-seed="'+bit+'"]').click()
                            $('#cxPick').click()
                          }
                          old=mask
                          $('#cxGrade').click()
                          if($('#cxVerdict').textContent.startsWith('通过'))winners.push(mask)
                        }
                        $('#cxEmpty').click()
                        return winners
                    }""")
                    assert sorted(result)==sorted(choices),result
                    print('PASS all 4096 candidate selections, four optimal triples')
                    for i in range(1,13):
                        q(f'[data-cx-seed="{i}"]').click()
                        for k in range(5):
                            q('#cxTrial').select_option(index=k)
                            for j,pre in enumerate(q('#cxData pre').all_text_contents()):
                                notes=[f'L{n}  {s}' for mode in (3,4) for n,s in groups[i,j,mode][k][2]]
                                assert pre.splitlines()==notes[:3]+['']+notes[3:],(i,j,k)
                    print('PASS line numbers and raw excerpts for both simulators, modes, seeds and repeats')
                for i in (1,2,4):
                    q(f'[data-cx-seed="{i}"]').click()
                    q('#cxPick').click()
                q('#cxGrade').click()
                assert '通过' in q('#cxVerdict').inner_text()
                q('[data-cx-seed="2"]').click()
                q('#cxData summary').first.click()
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                q('#cdcReview').screenshot(path=str(ROOT/f'output/playwright/cdc-review-{width}.png'),animations='disabled')
                q('#cxAttach').click()
                q('#cxAttach').click()
                s=json.loads(p.evaluate("localStorage.getItem('ic-academy.v1')"))
                assert not s['ran'] and not s['done']
                md=s['works']['6']
                assert md.count('# 跨时钟 FIFO 复核')==1 and 'PHANTOM read #401: FIFO underflow, stale=393' in md
                with p.expect_download() as f:q('#cxExport').click()
                assert md.endswith(f.value.path().read_text('utf-8-sig'))
                q('[data-cx-clear="2"]').click()
                q('#cxGrade').click()
                assert '前 400' in q('#cxVerdict').inner_text()
                def tamper(route):
                    doc=route.fetch().json()
                    doc['text']=doc['text'].replace('stale=393','stale=394')
                    route.fulfill(json=doc)
                p.route('**/api/text/*',tamper)
                p.reload()
                q('#cdcReview[data-state=error]').wait_for()
                assert not q('#cxAttach').count() and not errors,errors
                p.close()
                print('PASS',width,'comparison, overflow, week 7, deduplication, export and damaged evidence')
            assert not srv.batches.history()
        finally:
            browser.close()
            srv.shutdown()
            thread.join(timeout=5)
            srv.server_close()


if __name__=='__main__':run()
