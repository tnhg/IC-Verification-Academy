"""Independently audit CreditBridge coverage, enumerate all subsets, and exercise its course page."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from zipfile import ZipFile

ROOT = next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
LAB = ROOT/"labs/credit"
sys.dont_write_bytecode = True
FILES = ("coverage.csv","credit.full.log","uvm-order.log","uvm-infra.log")
RANDOM = (202,*range(1,11))
SEEDS = (101,*RANDOM,404,710,711,712,713,714,715)
# Count of distinct subsets at each observed number of unique covergroup bins.
HIST = {0:1,15:1,16:1,18:2,21:1,22:7,23:1,24:2,25:7,26:2,27:15,28:1,29:6,
        30:5,31:93,32:1216,33:4059,34:6961,35:4103,36:3,37:20,38:1,39:3,
        40:141,41:3114,42:29112,43:99942,44:15114,45:566,46:21078,47:121694,
        48:85984,49:8208,50:8192,51:16376,52:98256}


def counts(text):
    return [(key,int(n)) for key,n in re.findall(r"^UVM_(WARNING|ERROR|FATAL) *: *(\d+)$",text,re.M)]


def records():
    evidence=json.loads((LAB/"evidence.json").read_bytes())
    for name in (*FILES,"upstream.zip"):
        raw=(LAB/"logs"/name).read_bytes()
        assert sha256(raw).hexdigest()==evidence["logs/"+name],name
    matrix,full,order,infra=[(LAB/"logs"/name).read_text(encoding="utf8") for name in FILES]
    header,*rows=csv.reader(matrix.splitlines())
    bins=header[7:]
    assert header[:7]==["test","seed","accepted","outputs","flushed","pending","merged"]
    assert len(rows)==19 and len(bins)==len(set(bins))==52
    assert [int(r[1]) for r in rows]==list(SEEDS)
    assert full.splitlines()[0].endswith(" @ c619dc283a9b6e49dae6d36e19552d06afe3a28b")
    paths=re.findall(r"^\$ verilator_coverage --write merged.dat (.*)$",full,re.M)
    assert len(paths)==1
    paths=paths[0].split()
    assert len(set(paths))==len(paths)==len(rows)
    refs=[]
    selections={}
    union=set()
    with ZipFile(LAB/"logs/upstream.zip") as original:
        for row,path in zip(rows,paths):
            test=row[0]
            seed,accepted,sent,flushed,pending,merged=map(int,row[1:7])
            assert len(row)==len(header) and all(v.isdigit() for v in row[1:])
            assert accepted==sent+flushed and flushed==int(seed==710) and pending==0
            assert (test=="random")==bool(seed in RANDOM)
            prefix=("uvm/uvm_smoke" if seed==101 else f"uvm/uvm_regression_seed{seed}"
                    if seed in RANDOM else f"extra/{seed}")
            assert path==prefix+"/coverage.dat"
            # The simulator's per-bin rows are independent of the course CSV.
            raw=original.read(path+".bins").decode("ascii")
            raw_bins=re.findall(r"\x01h\x02__vlAnonCG_protocol_cg\.([^']+)' (\d+)$",raw,re.M)
            assert len(raw_bins)==52 and dict(raw_bins)==dict(zip(bins,row[7:])),(seed,path)
            log=original.read(prefix+"/run.log").decode("utf8")
            assert f"[RNTST] Running test cb_uvm_{test}_test..." in log
            assert f"[SB_ACTIVITY] accepted_inputs={accepted} observed_outputs={sent} pending=0" in log
            assert counts(log)==[("WARNING",0),("ERROR",0),("FATAL",0)]
            selections[seed]={k for k,v in raw_bins if int(v)>0}
            union |= selections[seed]
            assert merged==len(union)
            refs.append(f"UVM PASS {test} seed={seed} accepted={accepted} outputs={sent} "
                        f"flushed={flushed} pending=0 merged={merged}/52")
        for file,log in (("fifo_order",order),("infrastructure",infra)):
            entries=[n for n in original.namelist() if n.startswith("uvm_mutations/")
                     and n.endswith("/"+file+".run.log")]
            assert len(entries)==1 and original.read(entries[0]).decode("utf8")==log
    assert re.findall("^UVM PASS .*$",full,re.M)==refs
    assert "covergroup : 100.0% (   52/   52)" in full and "line       : 28.7%" in full
    assert "DETECTED_FUNCTIONAL fifo_order directed_rc=1 uvm_compile=0 uvm_rc=0 signature=SB_MISMATCH x75" in full
    assert "INFRASTRUCTURE_FAILURE unknown_test compile=0 uvm_rc=0 signature=INVTST" in full
    assert counts(order)==[("WARNING",0),("ERROR",75),("FATAL",0)]
    assert len(re.findall(r"^UVM_ERROR .* \[SB_MISMATCH\] got ",order,re.M))==75
    assert "[SB_ACTIVITY] accepted_inputs=75 observed_outputs=75 pending=0" in order
    assert "[SB_MISMATCH] got 00000000/2/0 expected d08ec002/2/0" in order
    # The later NOCOMP fatal occurs AFTER the summary snapshot.
    assert counts(infra)==[("WARNING",1),("ERROR",0),("FATAL",1)]
    assert infra.index("[INVTST]")<infra.index("--- UVM Report Summary ---")<infra.index("[NOCOMP]")
    assert "[SB_ACTIVITY]" not in infra and "cb_nonexistent_test" in infra
    assert len(selections[202])==31 and len(join(selections,RANDOM))==34
    assert selections[714]==selections[715] and len(selections[714])==22
    assert all("reset_cp.asserted" in v for v in selections.values())
    print("PASS 19 original covergroup extracts · 988 counters · 19 UVM summaries · order and infrastructure logs")
    return bins,selections


def join(selections,seeds):
    return set().union(*(selections[k] for k in seeds))


def exhaustive(bins,selections):
    bits=[sum(1<<i for i,b in enumerate(bins) if b in selections[k]) for k in SEEDS]
    histogram=Counter()
    winners=[Counter(),Counter()]
    minima=[set(),set()]
    masks={k:1<<i for i,k in enumerate(SEEDS)}
    groups=[sum(masks[s] for s in spec) for spec in ((404,),(713,),(714,715),RANDOM)]
    def visit(i,mask,hits):
        if i<len(bits):
            visit(i+1,mask,hits)
            visit(i+1,mask|(1<<i),hits|bits[i])
            return
        covered=hits.bit_count()
        histogram[covered]+=1
        # Check both directions of the inferred coverage criterion for every subset.
        assert (covered==52)==all(mask&group for group in groups),mask
        if covered==52:
            for required in [0,1] if mask&masks[710] else [0]:
                n=mask.bit_count()
                winners[required][n]+=1
                if n==4+required:
                    minima[required].add(frozenset(seed for seed in SEEDS if mask&masks[seed]))
    visit(0,0,0)
    assert sum(histogram.values())==1<<19 and dict(histogram)==HIST
    print("PASS 524288 subsets, hit distribution",dict(sorted(histogram.items())))
    for required,hist in enumerate(winners):
        fewest=min(hist)
        expected={frozenset((404,713,x,y)+((710,) if required else ())) for x,y in product((714,715),RANDOM)}
        assert min(hist)==4+required and hist[fewest]==len(expected)==22
        assert minima[required]==expected and sum(hist.values())==98256//(required+1)
        label="including seed 710" if required else "any"
        print(f"PASS {label} 52/52 total={sum(hist.values())} minimum={fewest} minimal_solutions={hist[fewest]}")
    return minima


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),page.viewport_size
    assert page.locator("#creditPlan").evaluate("e=>e.scrollWidth<=e.clientWidth+1"),page.viewport_size


def check_view(page,bins,table,chosen):
    selected=set(chosen)
    got=page.locator("#creditPlan").evaluate("""root=>{
      const list=s=>[...root.querySelectorAll(s)];
      return {stats:['Count','Hits','Missing','Reset','Note'].map(k=>root.querySelector('#cp'+k).textContent),
              seeds:list('[data-seed]:checked').map(n=>Number(n.dataset.seed)),
              bins:list('[data-bucket]').map(n=>[n.title,n.textContent]),
              gains:list('#cpRows small').map(n=>n.textContent)}
    }""")
    assert got["seeds"]==[seed for seed in SEEDS if seed in selected],got["seeds"]
    hits=join(table,selected)
    reset=710 in selected
    assert got["stats"][:4]==[f"{len(selected)} / 19",f"{len(hits)} / 52",
                              str(52-len(hits)),"已包含" if reset else "未包含"],got["stats"]
    note=got["stats"][4]
    if len(hits)<52:
        assert f"还缺 {52-len(hits)} 个桶" in note,note
    elif not reset:
        assert "未包含种子 710" in note
    else:
        assert "两项要求都满足" in note and ("最少" in note)==(len(selected)==5)
    assert got["bins"]==[[b,str(sum(b in table[k] for k in selected) or "×")] for b in bins]
    deltas=[]
    for seed in SEEDS:
        if seed in selected:
            deltas.append("独占 "+str(len(hits-join(table,selected-{seed}))))
        else:
            deltas.append("可补 "+str(len(table[seed]-hits)))
    assert got["gains"]==deltas,(selected,got["gains"],deltas)
    fit(page)


def evidence(page,key):
    q=page.locator
    lines=q(f"#cpReview [data-case='{key}'] pre").text_content().splitlines()
    assert len(lines)==4
    for i,s in enumerate(lines):
        file="credit.full.log" if not i else "uvm-"+key+".log"
        raw=(LAB/"logs"/file).read_text("utf8").splitlines()
        n,content=s[1:].split("  ",1)
        assert s.startswith("L") and raw[int(n)-1]==content,(key,s)
    assert "uvm_rc=0" in lines[0]
    if key=="order":
        assert "SB_MISMATCH" in lines[1] and "pending=0" in lines[2] and lines[3].endswith("75")
    else:
        assert "[INVTST]" in lines[1] and lines[2].endswith("1") and "[NOCOMP]" in lines[3]
    return "\n".join(lines)


def read_report(page,bins,table,selected):
    with page.expect_download() as pending:
        page.locator("#cpExport").click()
    dl=pending.value
    assert dl.suggested_filename=="credit-selection.md"
    md=dl.path().read_text("utf-8-sig")
    dl.delete()
    data=list(csv.reader((LAB/"logs/coverage.csv").read_text("utf8").splitlines()))[1:]
    hits=join(table,selected)
    assert f"选取 {len(selected)} / 19 份记录，命中 {len(hits)} / 52" in md
    assert "c619dc283a9b6e49dae6d36e19552d06afe3a28b" in md and "未启动仿真" in md
    missing=[b for b in bins if b not in hits]
    assert "未命中　"+("、".join(missing) or "无") in md
    for n,row in enumerate(data,2):
        line="| "+" | ".join(row[:5]+[str(n)])+" |"
        assert (line in md)==(int(row[1]) in selected),(n,md)
    for key in ("order","infra"):
        assert evidence(page,key) in md
    return md


def witness(page,bins,selection,index):
    count=list(csv.reader((LAB/"logs/coverage.csv").read_text("utf8").splitlines()))[1:]
    refs=[(r[1],str(n),r[index+7]) for n,r in enumerate(count,2) if int(r[index+7])>0]
    wanted=[ref for ref in refs if int(ref[0]) in selection]
    q=page.locator
    assert q("#cpBin").input_value()==bins[index]
    actual=q("#cpWitness").text_content()
    if wanted:
        assert re.findall(r"(\d+)（L(\d+)，(\d+) 次）",actual)==wanted,actual
    else:
        assert "未命中" in actual and re.findall(r"\d+",actual)==[ref[0] for ref in refs],actual
    assert q("#cpMarks [aria-pressed=true]").get_attribute("data-bucket")==str(index)


def inspect_page(page,base,width,bins,table,minima):
    q=page.locator
    page.goto(base+"#/lesson/job-credit-selection")
    q("#creditPlan[data-state=ready]").wait_for()
    assert q("#cpBin option").evaluate_all("els=>els.map(e=>e.value)")==bins
    assert q("#cpRows [data-seed]").count()==19
    order=q("#cpReview [data-case='order'] select")
    infra=q("#cpReview [data-case='infra'] select")
    def decide(text):
        q("#cpCheck").click()
        assert text in q("#cpVerdict").inner_text(),q("#cpVerdict").inner_text()
    check_view(page,bins,table,RANDOM)
    index=bins.index("backpressure_cp.one")
    q("#cpBin").select_option(value=bins[index])
    witness(page,bins,RANDOM,index)
    decide("先判断")
    order.select_option("pass")
    infra.select_option("pass")
    decide("SB_MISMATCH")
    order.select_option("issue")
    decide("INVTST")
    infra.select_option("infra")
    decide("18 个桶")
    md=read_report(page,bins,table,RANDOM)
    assert "没有选入" in md and "评审通过" not in md
    q("#cpNone").click()
    check_view(page,bins,table,[])
    assert not q("#cpVerdict").text_content()
    q('[data-seed="202"]').check()
    check_view(page,bins,table,[202])
    q('[data-seed="202"]').uncheck()
    q('[data-seed="710"]').check()
    check_view(page,bins,table,[710])
    q("#cpAll").click()
    check_view(page,bins,table,SEEDS)
    witness(page,bins,SEEDS,index)
    q("#cpRandom").click()
    check_view(page,bins,table,RANDOM)
    q("#cpSample").click()
    example={202,404,713,714}
    check_view(page,bins,table,example)
    decide("缺少复位")
    q('[data-seed="710"]').check()
    final=example|{710}
    check_view(page,bins,table,final)
    decide("评审通过")
    q(f"#cpMarks [data-bucket='{index}']").click()
    witness(page,bins,final,index)
    q('[data-seed="714"]').uncheck()
    check_view(page,bins,table,final-{714})
    witness(page,bins,final-{714},index)
    assert not q("#cpVerdict").text_content()
    q('[data-seed="715"]').check()
    final=(final-{714})|{715}
    check_view(page,bins,table,final)
    witness(page,bins,final,index)
    decide("评审通过")
    final_report=read_report(page,bins,table,final)
    assert "A0000002" in final_report and "评审通过" in final_report and "5 / 19" in final_report
    q("#cpAttach").click()
    q("#cpAttach").click()
    fit(page)
    if width==1440:
        # Exercise all 44 optimal sets with real change events, after click-path testing.
        for solutions in minima:
            for chosen in solutions:
                q("#cpRows").evaluate("""(el,seeds)=>{
                     for(const input of el.querySelectorAll('[data-seed]'))input.checked=seeds.includes(+input.dataset.seed);
                     el.querySelector('[data-seed]').dispatchEvent(new Event('change',{bubbles:true}))
                 }""",list(chosen))
                check_view(page,bins,table,chosen)
        q("#cpAll").click()
        for i,bucket in enumerate(bins):
            q("#cpBin").select_option(value=bucket)
            witness(page,bins,SEEDS,i)
    page.goto(base+"#/weeks/9")
    q("#work[data-week='8']").wait_for()
    saved=q("#work").input_value()
    assert saved.count(final_report)==1 and "选取 11 / 19" not in saved
    page.reload()
    assert q("#work").input_value()==saved
    print("PASS",width,"credit selectors, witnesses, row deltas, zero-exit classifications, Markdown and week 9")


def browser_test(bins,table,minima):
    from playwright.sync_api import sync_playwright
    sys.path.insert(0,str(ROOT))
    import server
    library,registry=server.library()
    project=next(c for c in library["projects"] if c["id"]=="credit")
    keys={f["path"][5:]:f["key"] for f in project["files"] if f["path"].startswith("logs/")
          and f["path"][5:] in FILES}
    assert set(keys)==set(FILES)
    errors=[]
    blocked=[]
    def readonly(handler):
        blocked.append(handler.path)
        handler.reply({},403)
    with tempfile.TemporaryDirectory() as tmp, server.make_server(0,Path(tmp)/"records") as srv:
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
                    p.set_default_timeout(7500)
                    return p
                for width in (320,390,1440):
                    page=fresh(width)
                    inspect_page(page,base,width,bins,table,minima)
                    page.close()
                for file,key in keys.items():
                    assert registry[key].resolve()==(LAB/"logs"/file).resolve()
                    page=fresh(320)
                    touched=[]
                    def damage(route):
                        response=route.fetch()
                        data=response.json()
                        assert data["text"]==(LAB/"logs"/file).read_text("utf8")
                        data["text"]=data["text"]+"\n"
                        touched.append(file)
                        route.fulfill(response=response,json=data)
                    page.route("**/api/text/"+key,damage)
                    page.goto(base+"#/lesson/job-credit-selection")
                    page.locator("#creditPlan[data-state=error] [role=alert]").wait_for()
                    assert touched and page.locator("#creditPlan [data-seed],#cpExport,#cpAttach").count()==0
                    fit(page)
                    page.close()
                browser.close()
            assert not errors and not blocked and not srv.batches.history(),(errors,blocked)
            print("PASS all 44 optimal selections, 52 bin lookups, 4 independently damaged files, no POST")
        finally:
            srv.shutdown()
            thread.join(timeout=5)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true",help="Skip the browser")
    args=parser.parse_args()
    bins,selections=records()
    minima=exhaustive(bins,selections)
    if not args.offline:
        browser_test(bins,selections,minima)


if __name__=="__main__":
    main()
