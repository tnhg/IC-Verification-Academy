"""APB IRQ_EN UVM bit-bash reader, evidence binding and integrity checks.

Run python -B tests/bash_scope_ui.py [--port 38180] [--shots DIR].
Fresh Chrome profiles. GET-only static records; never invoke simulation.
"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen

CASES={
    # choice, BASH pairs, error count, independent read, first highlighted pair
    'normal':   (1,12,0,4,4),
    'stuck':    (0,12,2,0,4),
    'masked':   (1,10,0,0,4),
    'preload':  (0,10,0,4,1),
    'resource': (1, 0,0,0,0),
}
PIN=re.compile(r'BASH_PIN ns=(\d+) n=(\d+) source=(\w+) wr=(\d) addr=14 strb=(\w) data=([0-9a-f]{8})')


def archive(base,db):
    result={}
    for name in (*CASES,'fixture'):
        item=db['bashScope'][name]
        raw=json.load(urlopen(base+'api/text/'+item['key'],timeout=20))['text'].replace('\r\n','\n')
        assert sha256(raw.encode()).hexdigest()==item['sha'],name
        result[name]=raw
    return result


def records(raw):
    pins=[]
    for i,line in enumerate(raw.splitlines(),1):
        if line.startswith('BASH_PIN '):
            ns,n,stage,wr,strb,value=PIN.fullmatch(line).groups()
            assert len(pins)+1==int(n)
            assert wr+strb==('1f' if len(pins)%2==0 else '00')
            pins.append((i,int(ns),stage,int(value,16)))
    return pins


def raw_lines(s,section,raw):
    # Every exposed line must be a literally matching line in this run.
    lines=raw.splitlines()
    entries=s.q(section+' [data-bash-line]').evaluate_all(
        'els=>els.map(el=>[Number(el.dataset.bashLine),el.textContent])')
    assert entries,section
    for n,shown in entries:
        assert 0<n<=len(lines) and shown==f'L{n} '+lines[n-1],(n,shown)
    return [n for n,_ in entries]


def fit(s):
    assert s.p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),s.p.url
    over=s.q('#bashScope').evaluate("""e=>[e,...e.querySelectorAll('pre,button,summary,.bsWord,#bsQuestion,#bsPinPair')]
        .filter(n=>n.clientWidth&&n.scrollWidth>n.clientWidth+1).map(n=>[n.tagName,n.id,n.scrollWidth,n.clientWidth])""")
    assert not over,(s.w,over)


def view(s,lesson):
    s.p.goto(s.base+'#/lesson/'+lesson)
    s.ready('lesson/'+lesson)
    root=s.q('#bashScope')
    expect(root).to_have_attribute('data-state','ready')
    expect(root).to_have_attribute('data-case','normal')
    expect(s.q('[data-bash-case]')).to_have_count(5)
    expect(s.q('#bsOutcome')).to_be_empty()
    expect(s.q('#bsReveal')).to_be_visible()
    assert not s.q('#bsTotals').count()
    return root


def exercise(s,lesson,files,full):
    root=view(s,lesson)
    initial=s.stored()
    fit(s)
    for name,(correct,pairs,errors,direct,index) in CASES.items():
        case=f'[data-bash-case="{name}"]'
        s.tap(case)
        expect(root).to_have_attribute('data-case',name)
        expect(s.q(case)).to_have_attribute('aria-pressed','true')
        expect(s.q('#bsOutcome')).to_be_empty()
        expect(s.q('#bsQuestion')).to_contain_text(name+'.log')
        # The direct evidence option must work without a graded answer.
        if name=='resource':
            s.tap('#bsReveal')
            expect(s.q('#bsFeedback')).to_contain_text('实测结果')
        s.tap(f'[data-bash-answer="{1-correct}"]')
        expect(s.q('#bsFeedback')).to_contain_text('再看一次')
        s.tap(f'[data-bash-answer="{correct}"]')
        expect(s.q('#bsFeedback')).to_contain_text('判断正确')
        expect(s.q('#bsTotals b')).to_have_text([f'{pairs} 写 · {pairs} 读',f'{errors} 次','一致' if direct else '不一致'])
        expect(s.q('#bsSummary strong')).to_have_text('2 次' if name in ('normal','stuck') else '0 次')
        expect(root).to_have_attribute('data-pair',str(index))
        fit(s)
        raw=files[name]
        pins=records(raw)
        assert len(pins)==pairs*2+(4 if name=='preload' else 2)
        assert pins[-1][3]==direct and pins[-2][3]==4
        expect(s.q('#bsSelect option')).to_have_count(len(pins)//2)
        s.tap('#bsRaw summary')

        def pair(i):
            assert root.get_attribute('data-pair')==str(i)
            w,r=pins[2*i:2*i+2]
            expect(s.q('#bsSelect')).to_have_value(str(i))
            word=s.q('#bsTransfer')
            expect(word).to_contain_text(w[2])
            for (n,time,stage,bits),label in zip((w,r),('写','读')):
                assert stage==w[2]
                expect(word).to_contain_text(f'{label} 0x{bits:02X}')
                expect(word).to_contain_text(f'{label} {time} ns · L{n}')
            expect(s.q('#bsTransfer .bsBit')).to_have_text([str((v[3]>>2)&1) for v in (w,r)])
            expected=[w[0],r[0]]
            if name=='stuck' and i in (4,5):
                expected.append(r[0]+1)
                expect(word).to_contain_text(f'UVM_ERROR · L{r[0]+1}')
            assert raw_lines(s,'#bsRaw',raw)==expected
            fit(s)

        pair(index)
        if name in ('normal','stuck'):
            assert [x[1] for x in pins[8:12]]==[335,365,395,425]
            assert [x[3] for x in pins[8:12]]==([4,4,0,0] if name=='normal' else [4,0,4,0])
            s.tap('#bsPinPair [data-bash-pair="5"]')
            pair(5)
            s.tap('#bsPrev')
            pair(4)
            s.tap('#bsNext')
            pair(5)
        elif name=='masked':
            assert [x[3] for x in pins[8:10]]==[8,8]
            expect(s.q('#bsTransfer')).to_contain_text('位 3')
            s.tap('#bsPinPair [data-bash-pair="3"]')
            pair(3)
            expect(s.q('#bsTransfer')).to_contain_text('位 1')
        elif name=='preload':
            assert all(x[3]&4 for x in pins[2:-2])
            assert [x[3] for x in pins[2:6]]==[5,5,4,4]
            expect(s.q('#bsSummary')).to_contain_text('0x3F')
            s.tap('#bsPinPair [data-bash-pair="0"]')
            pair(0)
            expect(s.q('#bsPrev')).to_be_disabled()
        else:
            assert all(x[2]=='DIRECT' for x in pins)
            expect(s.q('#bsPrev')).to_be_disabled()
        if s.args.shots and (full or name in ('stuck','resource')):
            s.q('#bsPinPair').screenshot(path=s.args.shots/f'{s.w}-{name}.png',animations='disabled')
        s.tap('#bsDirect')
        pair(len(pins)//2-1)
        expect(s.q('#bsNext')).to_be_disabled()
        s.tap('#bsLedger summary')
        expect(s.q('#bsLedger button')).to_have_count(len(pins)//2)
        fit(s)
        s.tap('#bsLedger button')
        pair(0)
        if full:
            for i in range(1,len(pins)//2):
                s.q('#bsSelect').select_option(str(i))
                pair(i)
        s.tap('#bsProof summary')
        proof=raw_lines(s,'#bsProof',raw)
        assert len(proof)==7
        expect(s.q('#bsProof')).to_contain_text('match='+('1' if direct else '0'))
        expect(s.q('#bsProof')).to_contain_text('EXIT 0')
        s.tap('#bsSource summary')
        shown=raw_lines(s,'#bsSource',files['fixture'])
        assert {26,39,188,193,197}.issubset(shown)
        if name=='resource':
            assert {153,154}.issubset(shown)
            expect(s.q('#bsSource')).to_contain_text('"NO_REG_BIT_BASH_TEST",0,this)')
        expect(s.q('#bsOutcome a')).to_have_attribute('href','#/project/apbi2s')
        fit(s)
    s.tap('[data-bash-next=normal]')
    expect(root).to_have_attribute('data-case','normal')
    expect(s.q('#bsFeedback')).to_contain_text('判断正确')
    current=s.stored()
    for k in ('done','wrong','ran','study','predict','checks'):
        assert current[k]==initial[k],k
    assert not s.errors,s.errors
    print('PASS',s.w,lesson,'five predictions, pairs, source and log lines, no credit',flush=True)


def reject(s,lesson,files):
    # Corrupt one input per load, including the fixture, then restore the original route.
    s.p.goto(s.base+'#/home')
    s.ready('home')
    for name,raw in files.items():
        url=s.base+'api/text/'+s.db['bashScope'][name]['key']
        damaged=raw.replace('addr=14','addr=10',1) if name!='fixture' else raw.replace('UVM_NO_CHECK','UVM_CHECK',1)
        assert raw!=damaged
        s.p.route(url,lambda route:route.fulfill(json={'text':damaged}))
        s.p.goto(s.base+'#/lesson/'+lesson)
        s.ready('lesson/'+lesson)
        expect(s.q('#bashScope')).to_have_attribute('data-state','error')
        expect(s.q('#bashScope [role=alert]')).to_be_visible()
        expect(s.q('#bashScope button')).to_have_count(0)
        s.p.unroute(url)
        s.p.goto(s.base+'#/home')
        s.ready('home')
    view(s,lesson)
    print('PASS six separate corrupt files refused and clean evidence recovered',flush=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int)
    ap.add_argument('--shots',type=Path)
    args=ap.parse_args()
    args.preview=None
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base,sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        db=json.load(urlopen(base+'api/library',timeout=30))
        files=archive(base,db)
        for width,lesson in [(1440,'uvm-bash-flip'),(320,'uvm-bash-mask'),(390,'job-bash-review')]:
            s=Session(browser,base,db,width,args)
            if width==320:
                s.tap('#header [data-action=theme]')
            exercise(s,lesson,files,width==1440)
            if width==390:
                reject(s,lesson,files)
            s.ctx.close()
        browser.close()


if __name__=='__main__':
    main()
