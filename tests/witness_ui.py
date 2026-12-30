"""Audit the full FIFO prefix experiment and replay it from isolated lesson pages."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
import tempfile
import threading

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
LAB = ROOT/"labs/syncfifo"
LOG = LAB/"logs/witness.log"
sys.dont_write_bytecode = True

FILTERS = ("free","apart","late","last")
LABELS = ("kept","none","waiting","caught")
LESSONS = ("job-bound","sv-full-witness","sv-env-filter")
# Number retained and their partitions for each independent environment.
COUNTS = {
    2: ((4,4,0,0),(3,3,0,0),(2,2,0,0),(2,2,0,0)),
    3: ((8,7,1,0),(5,5,0,0),(4,4,0,0),(4,4,0,0)),
    4: ((16,11,3,2),(8,8,0,0),(8,7,1,0),(8,7,0,1)),
    5: ((32,16,6,10),(13,12,1,0),(16,11,3,2),(16,11,0,5)),
    6: ((64,22,10,32),(21,17,3,1),(32,16,6,10),(32,16,0,16)),
}


@dataclass(frozen=True)
class Edge:
    line: int
    text: str
    wr: int
    before: int
    full: int
    after: int


def words(n):
    return ["".join(bits) for bits in product("01",repeat=n)]


def belongs(bits,policy):
    if policy=="free":
        return True
    if policy=="apart":
        return all(a=="0" or b=="0" for a,b in zip(bits,bits[1:]))
    if policy=="late":
        return bits[0]=="0"
    assert policy=="last"
    return bits[-1]=="0"


def result(bits):
    # No reads. A third pulse is the first request to write an already full queue.
    pulses=[k for k,b in enumerate(bits,1) if b=="1"]
    if len(pulses)<3:
        return "none",None
    return ("waiting" if pulses[2]==len(bits) else "caught"),pulses[2]


def matrix(n,policy):
    return {s:(result(s)[0] if belongs(s,policy) else "outside") for s in words(n)}


def offline():
    hashes=json.loads((LAB/"evidence.json").read_bytes())
    assert sha256(LOG.read_bytes()).hexdigest()==hashes["logs/witness.log"]
    assert sha256((LAB/"witness.sv").read_bytes()).hexdigest()==hashes["witness.sv"]
    lines=iter(enumerate(LOG.read_text(encoding="utf8").splitlines(),1))
    # Model occupancy transitions directly, without calling the generator or UI.
    legal=((0,1),(1,2),(2,2))
    broken=((0,1),(1,2),(2,3),(3,0))
    traces={}
    for mode,table in (("normal",legal),("BUG_1",broken)):
        assert next(lines)[1]=="RTL "+mode
        for n in COUNTS:
            for mask,s in enumerate(words(n)):
                used=0
                trace=[]
                for tick,b in enumerate(s,1):
                    i,text=next(lines)
                    wr=int(b)
                    full=int(used==2)
                    update=table[used][wr]
                    assert text==(f"TRACE n={n} mask={mask} t={tick} wr={wr} pre={used} "
                                  f"full={full} after={update}"),(mode,s,i,text)
                    trace.append(Edge(i,text,wr,used,full,update))
                    used=update
                traces.setdefault(s,[]).append(trace)
        assert next(lines)[1]=="DONE paths=124 edges=640"
        assert re.fullmatch(r"witness\.sv:\d+: \$finish called at 7646000 \(1ps\)",next(lines)[1])
    assert next(lines,None) is None
    assert len(traces)==124 and sum(len(t) for pair in traces.values() for t in pair)==1280
    for s,(good,bad) in traces.items():
        kind,trigger=result(s)
        for trace in (good,bad):
            first=next((i for i,row in enumerate(trace,1) if row.full and row.wr),None)
            assert first==trigger
        if kind=="caught":
            assert good[trigger].before==2 and bad[trigger].before==3
        if trigger:
            assert good[trigger-1].after==2 and bad[trigger-1].after==3
    solutions=[]
    for n,counts in COUNTS.items():
        for policy,total in zip(FILTERS,counts):
            expected=matrix(n,policy)
            histogram=Counter(expected.values())
            got=(len(expected)-histogram["outside"],*(histogram[k] for k in LABELS[1:]))
            assert got==total and sum(got[1:])==got[0],(n,policy,got,total)
            if policy=="apart":
                solutions.extend(s for s,status in expected.items() if status=="caught")
    assert solutions==["101010"]
    print("PASS 124 paths x two RTL variants, 1280 measurements, 20 matrices, unique separated-write failure 101010",flush=True)
    return traces


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),(page.url,page.viewport_size)
    assert page.locator("#witnessLab").evaluate("e=>e.scrollWidth<=e.clientWidth+1"),page.viewport_size


def navigate(page,base,lesson):
    page.goto(base+"#/lesson/"+lesson)
    page.locator(f'#main[data-route="lesson/{lesson}"] #witnessLab[data-state=ready]').wait_for()


STATUS = {"outside":"被筛掉","none":"未触发","waiting":"待定","caught":"已检出"}
RULE = {"free":"允许任意写请求","apart":"禁止连续写","late":"首拍不写","last":"末拍不写"}
START = {"sv-full-witness":("111","free"),"sv-env-filter":("1110","free"),"job-bound":("1010","apart")}


def ledger(traces,bits):
    return "\n\n".join(label+"\n"+"\n".join(f"L{item.line}  {item.text}" for item in seq)
                      for label,seq in zip(("正常","BUG_1"),traces[bits]))


def view(bits,policy,traces):
    status,trigger=result(bits)
    kind=status if belongs(bits,policy) else "outside"
    good,bad=traces[bits]
    n=len(bits)
    cells=["拍号",*map(str,range(1,n+1)),
           "写请求",*bits,
           "正常",*(str(x.before) for x in good),
           "故障",*(str(x.before) for x in bad),
           "检查",*("起" if t==trigger else "查" if trigger and t==trigger+1 else "·" for t in range(1,n+1))]
    colors=["wvBegin" if t==trigger else "wvEnd" if trigger and t==trigger+1 else "" for t in range(1,n+1)]*5
    return {"bits":bits,"outcome":kind,"selection":[bits],"raw":ledger(traces,bits),
            "cells":cells,"colors":colors,"moreDisabled":n==6,
            "buttons":[[str(i),b,"true" if b=="1" else "false"] for i,b in enumerate(bits)]}


READ = """root=>{
    const list=s=>[...root.querySelectorAll(s)]
    return {bits:root.dataset.bits,outcome:root.dataset.outcome,
        selection:list('#wvMatrix [aria-pressed=true]').map(el=>el.dataset.wvBits),
        raw:root.querySelector('#wvTrace pre').textContent,
        cells:list('#wvPlot > *').map(el=>el.textContent),
        colors:list('#wvPlot > span').map(el=>el.className),
        moreDisabled:root.querySelector('#wvMore').disabled,
        buttons:list('#wvPlot [data-wv-pos]').map(el=>[el.dataset.wvPos,el.textContent,el.getAttribute('aria-pressed')])}
}"""


def verify_path(page,traces,bits,policy):
    actual=page.locator("#witnessLab").evaluate(READ)
    assert actual==view(bits,policy,traces),(bits,policy,actual)
    explain=page.locator("#wvExplain").text_content()
    expected={"none":"没有触发","waiting":"待定","caught":"抓住了错误","outside":"排除"}
    assert expected[actual["outcome"]] in explain,explain
    fit(page)


def grade_hint(bits,policy):
    if policy!="apart":
        return "先选择"
    if not belongs(bits,policy):
        return "违反限制"
    return {"none":"还没有发生满写","waiting":"触发见证","caught":"通过 · 101010"}[result(bits)[0]]


def all_paths(page,traces):
    q=page.locator
    accepted=[]
    total=0
    for n in COUNTS:
        q("#wvLength").select_option(str(n))
        for policy in FILTERS:
            q("#wvFilter").select_option(policy)
            check_grid(page,n,policy)
            # Active controls are re-created per click. Resolve each button afresh.
            rows=q("#witnessLab").evaluate("""root=>{
                const read="""+READ+"""
                const $=sel=>root.querySelector(sel)
                const paths=[...root.querySelectorAll('#wvMatrix button')].map(b=>b.dataset.wvBits)
                return paths.map(s=>{
                    $('#wvMatrix [data-wv-bits="'+s+'"]').click()
                    const before=$('#wvVerdict').textContent
                    $('#wvJudge').click()
                    return [before,read(root),$('#wvVerdict').textContent]
                })
            }""")
            assert len(rows)==2**n
            for bits,(before,actual,hint) in zip(words(n),rows):
                assert before=="" and grade_hint(bits,policy) in hint,(bits,policy,before,hint)
                assert actual==view(bits,policy,traces),(bits,policy,actual)
                if hint.startswith("通过"):
                    accepted.append((policy,bits))
                total+=1
    assert accepted==[("apart","101010")] and total==496
    print("PASS 496 real matrix choices, every plot, UTF-8 log line and verdict; only apart + 101010 accepted",flush=True)


def check_grid(page,n,policy):
    q=page.locator
    assert q("#wvLength").input_value()==str(n)
    assert q("#wvFilter").input_value()==policy
    tiles=q("#wvMatrix [data-wv-bits]").evaluate_all("""nodes=>nodes.map(node=>[
            node.dataset.wvBits,node.dataset.state,node.querySelector('b').textContent,node.querySelector('small').textContent,node.disabled])""")
    states=matrix(n,policy)
    assert tiles==[[s,state,s,STATUS[state],False] for s,state in states.items()],(n,policy,tiles)
    kept,none,waiting,caught=COUNTS[n][FILTERS.index(policy)]
    summary=q("#wvSummary").text_content()
    assert list(map(int,re.findall(r"\d+",summary)))==[2**n,2**n-kept,waiting+caught,caught],summary
    assert len(tiles)==2**n
    stats=q("#wvTotals [data-wv-stat]").evaluate_all("""els=>els.map(e=>[e.dataset.wvStat,e.textContent.trim()])""")
    assert len(stats)==4 and dict(stats)==dict(zip(LABELS,map(str,COUNTS[n][FILTERS.index(policy)]))),(n,policy,stats)
    fit(page)


def report(page,traces,bits,policy,judged):
    with page.expect_download() as pending:
        page.locator("#wvExport").click()
    download=pending.value
    assert download.suggested_filename==f"fifo-{bits}.md"
    md=download.path().read_text(encoding="utf-8-sig")
    download.delete()
    assert "910320179f77c9fd10a5a360f47b815938b0eb7d" in md and "logs/witness.log" in md
    n=len(bits)
    kept,none,waiting,caught=COUNTS[n][FILTERS.index(policy)]
    assert f"限制为{RULE[policy]}，共 {2**n} 条输入，保留 {kept} 条。" in md
    assert f"未触发 {none}，待定 {waiting}，次拍完成且检出 BUG_1 的有 {caught} 条。" in md
    assert f"选中 {bits} · {STATUS[matrix(n,policy)[bits]]}" in md
    assert page.locator("#wvExplain").text_content() in md
    assert md.count(ledger(traces,bits))==1 and md.count("\nL")==2*len(bits)
    assert ("练习反馈" in md)==judged and "无补拍" in md
    if judged:
        assert grade_hint(bits,policy) in md
    return md


def inspect_page(page,base,width,traces):
    q=page.locator
    if width==390:
        page.goto(base+"#/home")
        page.get_by_role("button",name="深色模式").click()
    for lesson in ("sv-full-witness","sv-env-filter","job-bound"):
        navigate(page,base,lesson)
        bits,policy=START[lesson]
        assert q("#wvLength option").evaluate_all("els=>els.map(e=>e.value)")==list(map(str,COUNTS))
        assert q("#wvFilter option").evaluate_all("els=>els.map(e=>e.value)")==list(FILTERS)
        assert q("#witnessLab a[href='#/project/syncfifo/run']").count()==1
        assert not q("#wvTrace").is_visible() and not q("#wvVerdict").text_content()
        check_grid(page,len(bits),policy)
        verify_path(page,traces,bits,policy)
        q("#wvRaw").click()
        assert q("#wvTrace").is_visible()
        q("#wvHeader").click()
        assert q("#wvMatrix").is_visible()
        fit(page)
        if lesson!="job-bound":
            q("#wvClass[data-state=ready] summary").click()
            shown=q("#wvClass pre").inner_text()
            assert ('CAUGHT bits=1110 n=4 used=2 bad=3' in shown if lesson=='sv-full-witness' else 'PATH bits=1010 allow=1011' in shown)
            assert not q('#wvJudge').is_visible()
            fit(page)
        if lesson=="sv-full-witness":
            q(".wvChallenge summary").click()
            q("#wvMore").click()
            verify_path(page,traces,"1110","free")
            q("#wvJudge").click()
            assert grade_hint("1110","free") in q("#wvVerdict").text_content()
            q("#wvRaw").click()
            assert not q("#wvTrace").is_visible()
        elif lesson=="sv-env-filter":
            for key in FILTERS:
                q("#wvFilter").select_option(key)
                check_grid(page,4,key)
                verify_path(page,traces,"1110",key)
    q('#wvLength').select_option('6')
    q('#wvSubset').select_option('caught')
    assert q('#wvMatrix button:visible').count()==1
    q('#wvMatrix button:visible').click()
    assert q('#wvChosen').evaluate('b=>b.getBoundingClientRect().top>=0 && b.getBoundingClientRect().bottom<innerHeight')
    q('#wvSubset').select_option('all')
    q("#wvReset").click()
    verify_path(page,traces,"10","apart")
    q("#wvJudge").click()
    assert grade_hint("10","apart") in q("#wvVerdict").text_content()
    for s in ("100","1000","10000"):
        q("#wvMore").click()
        assert not q("#wvVerdict").text_content()
        verify_path(page,traces,s,"apart")
    q('[data-wv-bits="11100"]').click()
    verify_path(page,traces,"11100","apart")
    q("#wvJudge").click()
    assert grade_hint("11100","apart") in q("#wvVerdict").inner_text()
    excluded=report(page,traces,"11100","apart",True)
    q('[data-wv-bits="10101"]').click()
    assert not q("#wvVerdict").text_content()
    q("#wvJudge").click()
    assert grade_hint("10101","apart") in q("#wvVerdict").inner_text()
    verify_path(page,traces,"10101","apart")
    q("#wvMore").click()
    assert q("#wvMore").is_disabled() and not q("#wvVerdict").text_content()
    verify_path(page,traces,"101010","apart")
    q("#wvJudge").click()
    assert grade_hint("101010","apart") in q("#wvVerdict").inner_text()
    q('[data-wv-pos="1"]').click()
    assert q('[data-wv-pos="1"]').evaluate("e=>e===document.activeElement")
    assert not q("#wvVerdict").text_content()
    verify_path(page,traces,"111010","apart")
    stale=report(page,traces,"111010","apart",False)
    assert "通过 · 101010" not in stale
    q('[data-wv-pos="1"]').press("Space")
    verify_path(page,traces,"101010","apart")
    q("#wvJudge").click()
    q("#wvLength").select_option("5")
    assert not q("#wvVerdict").text_content()
    verify_path(page,traces,"10101","apart")
    q("#wvLength").select_option("6")
    q("#wvJudge").click()
    q("#wvFilter").select_option("free")
    assert not q("#wvVerdict").text_content()
    verify_path(page,traces,"101010","free")
    q("#wvFilter").select_option("apart")
    q("#wvJudge").click()
    verify_path(page,traces,"101010","apart")
    final=report(page,traces,"101010","apart",True)
    q("#wvAttach").click()
    q("#wvAttach").click()
    fit(page)
    if width==1440:
        all_paths(page,traces)
    page.goto(base+"#/weeks/10")
    q("#work[data-week='9']").wait_for()
    copy=q("#work").input_value()
    assert copy.count(final)==1 and excluded not in copy and stale not in copy
    page.reload()
    q("#work[data-week='9']").wait_for()
    assert q("#work").input_value()==copy
    print(f"PASS {width}px 3 lesson defaults, 4 filters, extension, controls, Markdown and week 10 deduplication",flush=True)


def damaged(fresh,base,key):
    original=LOG.read_text(encoding="utf8")
    variants=[
        original.replace("wr=0 pre=0 full=0 after=0","wr=0 pre=0 full=0 after=1",1),
        original.replace("t=6 wr=1 pre=1 full=0 after=2\nDONE paths=124 edges=640",
                         "t=6 wr=1 pre=1 full=0 after=3\nDONE paths=124 edges=640",1),
        original.split("RTL BUG_1")[0],
        original+"\n",
    ]
    assert all(text!=original for text in variants)
    page=fresh(320)
    touched=[]
    for i,body in enumerate(variants):
        def damage(route):
            touched.append(i)
            route.fulfill(json={"text":body})
        page.route("**/api/text/"+key,damage)
        page.goto(base+"#/lesson/"+LESSONS[i%3])
        page.locator("#witnessLab[data-state=error] [role=alert]").wait_for()
        assert touched[-1]==i
        assert page.locator("#wvExport,#wvJudge,#wvPlot,#wvMatrix,#wvAttach").count()==0
        fit(page)
        page.unroute("**/api/text/"+key,damage)
    page.reload()
    page.locator("#witnessLab[data-state=ready]").wait_for()
    page.close()
    print("PASS 4 rejected evidence edits or truncations and recovery",flush=True)


def browser_test(traces):
    from playwright.sync_api import sync_playwright
    sys.path.insert(0,str(ROOT))
    import server
    library,registry=server.library()
    project=next(c for c in library["projects"] if c["id"]=="syncfifo")
    [logkey]=[f["key"] for f in project["files"] if f["path"]=="logs/witness.log"]
    assert registry[logkey].resolve()==LOG.resolve()
    errors=[]
    blocked=[]
    def readonly(handler):
        blocked.append(handler.path)
        handler.reply({},403)
    with tempfile.TemporaryDirectory(prefix="fifo-witness-") as tmp, server.make_server(0,Path(tmp)/"records") as srv:
        srv.RequestHandlerClass=type("ReadOnly",(srv.RequestHandlerClass,),
                                    {"do_POST":readonly,"log_message":lambda *args:None})
        base=f"http://127.0.0.1:{srv.server_port}/"
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel="chrome")
                def fresh(width):
                    p=browser.new_page(viewport={"width":width,"height":890})
                    p.on("pageerror",lambda error:errors.append(str(error)))
                    p.set_default_timeout(9000)
                    return p
                for width in (320,390,1440):
                    page=fresh(width)
                    inspect_page(page,base,width,traces)
                    page.close()
                damaged(fresh,base,logkey)
                browser.close()
            assert not errors and not blocked and not srv.batches.history(),(errors,blocked)
            print("PASS isolated read-only server, no browser errors, POSTs or simulations",flush=True)
        finally:
            srv.shutdown()
            thread.join(timeout=5)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true",help="Inspect measurements and truth table only")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Enable Python assertions.")
    traces=offline()
    if not args.offline:
        browser_test(traces)


if __name__=="__main__":
    main()
