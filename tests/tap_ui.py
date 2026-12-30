"""CreditBridge observation exercises: disposable read-only course server and private Chrome."""
import argparse
import hashlib
from pathlib import Path
import re
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT = next(d for d in Path(__file__).resolve().parents if (d/"server.py").is_file())
sys.dont_write_bytecode = True
sys.path.insert(0,str(ROOT))
import server

# Per exercise: first visible difference in an active sampling path, consequence, final tick, source.
CASES = {
    "tap-route": (2,2,3,"function void connect_phase"),
    "tap-order": (2,4,4,"function void publish"),
    "tap-reset": (3,5,5,"task read_ahead"),
}


def replay(case, files):
    """Independent hand checks. At t=0 there is configuration, at tick 1 no callback-order divergence."""
    name = case["id"]
    first, consequence, count, method = CASES[name]
    logs = [files[case[k]].read_text(encoding="utf8") for k in ("logKey","faultLogKey")]
    assert case["logDigests"] == [hashlib.sha256(log.encode()).hexdigest() for log in logs]
    for k, path in (("fixtureKey","src/fixture.sv"), ("key",case["file"])):
        text = files[case[k]].read_text(encoding="utf8")
        assert ("class tap_test" if k=="fixtureKey" else method) in text
        sha = hashlib.sha256(text.encode()).hexdigest()
        assert all(f"SOURCE {path} SHA256 {sha}" in log for log in logs)
    both = []
    for mode, log in enumerate(logs):
        normal = not mode
        header = f"TAP_BEGIN ns=0 case={name} fault={mode} in_links=2 out_links={1 if mode and name=='tap-route' else 2}"
        assert log.count(header) == 1
        body = case["faultResult" if mode else "result"]
        assert body in log and f"ticks={count} " in body and f"end_ns={count*10-4}" in body
        assert log.count("UVM_ERROR fixture.sv(") == mode
        assert log.count("[TAP_CHECK] observation path disagrees for "+name) == mode
        timeline = {t:{"calls":[]} for t in range(1,count+1)}
        for line in log.splitlines():
            if not line.startswith("TAP_") or line.startswith("TAP_BEGIN "):
                continue
            record,*tokens = line.split()
            data = dict(token.split("=") for token in tokens)
            tick = int(data.pop("tick"))
            assert int(data.pop("ns")) == 10*tick-5
            if record == "TAP_CALL":
                timeline[tick]["calls"].append((data["port"],data["data"],int(data["seen"])))
            elif record == "TAP_PIN":
                timeline[tick]["pins"] = data
            else:
                assert record not in timeline[tick]
                timeline[tick][record] = {key:int(val) for key,val in data.items()}
        for n,row in timeline.items():
            pins, raw, fifo = row["pins"], row["TAP_RAW"], row["TAP_FIFO"]
            assert raw["accepted"] == raw["paired"]+raw["cancel"]+raw["pending"] and raw["bad"] == 0
            assert raw["accepted"] == fifo["in_seen"] and fifo["out_seen"] == raw["paired"] + raw["extra"]
            assert [op for op,_,_ in row["calls"]] == [
                op for op in pins["order"] if op in "IO" and pins["push" if op=="I" else "pop"] == "1"]
            for op, data, number in row["calls"]:
                assert data == pins["din" if op=="I" else "dout"]
                assert number == fifo["in_seen" if op=="I" else "out_seen"]
            if name == "tap-route":
                assert fifo["out_fifo"] == (n-1 if normal else 0)
                assert fifo["in_fifo"] == min(n,2)
            elif name == "tap-order":
                assert pins["order"] == ("OI" if normal else "IO")
                cb = row["TAP_ORDER"]
                assert (cb["paired"],cb["extra"],cb["pending"],cb["bad"]) == (
                    (3,0,0,0) if n==4 and mode else (raw["paired"],raw["extra"],raw["pending"],0))
            else:
                held, epoch, cross = ((1,0,0),(1,0,0), (mode,0 if mode else -1,0),
                    (1,0 if mode else 1,0), (mode,1 if mode else -1,mode))[n-1]
                row_reset = row["TAP_RESET"]
                assert (row_reset["held"],row_reset["held_epoch"],row_reset["cross"]) == (held,epoch,cross)
                assert row_reset["paired"] == int(n==5) and row_reset["bad"] == 0
                assert fifo["in_fifo"] == int(n==2 or n==4 and mode) and fifo["out_fifo"] == 0
                assert raw["cancel"] == (2 if n >= 3 else 0)
        both.append(timeline)
    for t in range(1,count+1):
        a,b = (timeline[t] for timeline in both)
        assert a["TAP_RAW"] == b["TAP_RAW"]
        if t == 1:
            assert a["calls"] == b["calls"]  # one input only
    key = {"tap-route":"TAP_FIFO","tap-order":"calls","tap-reset":"TAP_RESET"}[name]
    outcome = {"tap-route":"TAP_FIFO","tap-order":"TAP_ORDER","tap-reset":"TAP_RESET"}[name]
    changes = [t for t in both[0] if both[0][t][key] != both[1][t][key]]
    affected = [t for t in both[0] if (both[0][t][outcome]["cross"] != both[1][t][outcome]["cross"]
                if name=="tap-reset" else both[0][t][outcome] != both[1][t][outcome])]
    assert (changes[0],affected[0]) == (first,consequence)
    if name == "tap-order":
        assert both[0][4]["TAP_RAW"] == dict(accepted=3,paired=2,extra=1,cancel=0,pending=1,bad=0)
    if name == "tap-route":
        assert both[1][3]["TAP_FIFO"] == dict(in_seen=2,out_seen=2,in_fifo=2,out_fifo=0)
    return [l.splitlines() for l in logs]


def navigate(page, base, route):
    url = base + "/#/" + route
    if url == page.url:
        page.reload()
    else:
        page.goto(url)
    page.locator(f'#main[data-route="{route}"]').wait_for()


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (page.url,page.viewport_size)
    assert page.locator("#tapLab").evaluate("n=>n.scrollWidth<=n.clientWidth+1")


def check_lesson(page, case, source, files):
    name = case["id"]
    page.locator(f'#main .article a[href="#/lesson/{case["lesson"]}"]').first.click()
    lines = files[source["key"]].read_text(encoding="utf8").splitlines()
    start,end = source["line"],source["end"]
    entries = page.locator("#sourceCode .lit")
    expect(entries).to_have_count(end-start+1)
    assert entries.all_text_contents() == [str(i)+lines[i-1] for i in range(start,end+1)]
    expect(page.locator(f'#main .article a[href="{source["url"]}"]')).to_have_count(1)
    page.locator(f'#main .article a[href="#/practice/{name}"]').first.click()
    page.locator(f'#main[data-route="practice/{name}"] #tapLab[data-state=ready][data-tick="1"]').wait_for()


def prediction(page, case, logs):
    name = case["id"]
    for value, flag in (((case["answer"]+1)%3,"bad"),(case["answer"],"right")):
        page.locator(f'[data-action="predict:{value}"]').click()
        expect(page.locator(f"#prediction .feedback.{flag}")).to_be_visible()
    for result in ("result","faultResult"):
        expect(page.locator("#prediction .feedback pre")).to_contain_text(case[result])
    for index,action in enumerate(("svLog","svFaultLog")):
        page.locator(f'[data-action="{action}:{name}"]').click()
        expect(page.locator("#dialog pre.log")).to_be_visible()
        assert page.locator("#dialog pre.log").text_content().splitlines() == logs[index]
        page.keyboard.press("Escape")
    fit(page)


def parse_fields(lines, prefix):
    [text] = [s for s in lines if s.startswith(prefix + " ")]
    return dict(piece.split("=",1) for piece in text.split()[1:])


def verify_tick(page, name, raw, n):
    q = page.locator
    count = CASES[name][2]
    expect(q("#tapLab")).to_have_attribute("data-tick",str(n))
    expect(q("[data-tap-step][aria-pressed=true]")).to_have_attribute("data-tap-step",str(n))
    assert q("#tapPrev").is_disabled() == (n==1) and q("#tapNext").is_disabled() == (n==count)
    grouped, rendered = [], []
    for label, log in zip(("正常组","故障组"),raw):
        events = [(i,text) for i,text in enumerate(log,1) if text.startswith("TAP_BEGIN ") or
                  text.startswith("TAP_") and f" tick={n} " in text]
        grouped.append([s for _,s in events])
        rendered.append(label+"\n"+"\n".join(f"L{i}  {s}" for i,s in events))
    assert q("#tapRaw").text_content() == "\n\n".join(rendered)
    wanted = []
    def add(label, fn):
        a,b = [fn(z) for z in grouped]
        wanted.append([label,a,b,a!=b])
    def column(label, prefix, key):
        add(label,lambda z:parse_fields(z,prefix)[key])
    def calls(z):
        return " → ".join("出" if " port=O " in line else "入"
                          for line in z if line.startswith("TAP_CALL ")) or "无"
    add("回调顺序",calls)
    for label,key in (("输入回调","in_seen"),("输出回调","out_seen"),
                      ("输入 FIFO 深度","in_fifo"),("输出 FIFO 深度","out_fifo")):
        column(label,"TAP_FIFO",key)
    if name=="tap-order":
        for label,key in (("回调已配对","paired"),("回调多余","extra"),("回调待配对","pending")):
            column(label,"TAP_ORDER",key)
    elif name=="tap-reset":
        column("预取槽有效","TAP_RESET","held")
        add("预取轮次",lambda z:parse_fields(z,"TAP_RESET")["held_epoch"].replace("-1","空"))
        column("载荷错","TAP_RESET","bad")
        column("跨轮配对","TAP_RESET","cross")
    else:
        column("输出订阅者","TAP_BEGIN","out_links")
        column("直接配对","TAP_RAW","paired")
    observed = q("#tapCompare .tapTable>div:not(:first-child)").evaluate_all("""lines=>lines.map(row=>
         [...[...row.children].map(x=>x.textContent), row.classList.contains('tapDelta')])""")
    assert observed == wanted, (name,n,observed,wanted)
    pin = parse_fields(grouped[0],"TAP_PIN")
    values = [pin[key].upper() if pin[flag]=="1" else "—" for key,flag in (("din","push"),("dout","pop"))]
    assert q("#tapCompare .tapPins b").all_text_contents() == values
    expect(q("#tapCompare .titleline")).to_contain_text(f"{10*n-5} ns")
    direct = parse_fields(grouped[0],"TAP_RAW")
    text = q("#tapCompare .tapDirect").inner_text()
    for label,key in (("配对","paired"),("多余","extra"),("取消","cancel"),("待配","pending")):
        assert f"{label} {direct[key]}" in text
    assert q("#tapWhy").inner_text().strip()
    fit(page)


def fixture(page, body, span):
    page.locator("#tapFixture").click()
    expect(page.locator("#dialog")).to_contain_text("class tap_test")
    start,end = span
    target = page.locator("#dialog .lit")
    expect(target).to_have_count(end-start+1)
    assert target.all_text_contents() == [str(n)+body[n-1] for n in range(start,end+1)]
    page.keyboard.press("Escape")
    expect(page.locator("#dialog")).not_to_be_visible()


def verify_page(page, base, case, files, logs, lesson, width, shots):
    name = case["id"]
    first, consequence, count, func = CASES[name]
    q = page.locator
    navigate(page,base,"practice/"+name)
    expect(q("#tapLab")).to_have_attribute("data-state","ready")
    expect(q("#predictCode")).to_contain_text(func)
    assert not q("#prediction .feedback").count()
    assert q('#tapLab a[href="#/project/credit"]').count() == 1
    assert q("[data-tap-step]").count() == count
    assert "TAP_CHECK" not in q("#tapLab").text_content()
    verify_tick(page,name,logs,1)
    fixture_src = files[case["fixtureKey"]].read_text(encoding="utf8").splitlines()
    fixture(page,fixture_src,(72,101))
    q("#tapNext").click()
    verify_tick(page,name,logs,2)
    q("#tapPrev").click()
    verify_tick(page,name,logs,1)
    q("#tapDiff").click()
    verify_tick(page,name,logs,first)
    q("#tapConsequence").click()
    verify_tick(page,name,logs,consequence)
    fixture(page,fixture_src,(51,70))
    verify_tick(page,name,logs,consequence)
    if shots:
        shots.mkdir(parents=True,exist_ok=True)
        q("#tapLab").screenshot(path=str(shots/f"{name}-{width}.png"))
    q("#tapLab details summary").click()
    expect(q("#tapRaw")).to_be_visible()
    for tick in range(1,count+1):
        q(f'[data-tap-step="{tick}"]').click()
        verify_tick(page,name,logs,tick)
    expect(q("#tapNext")).to_be_disabled()
    prediction(page,case,logs)
    check_lesson(page,case,lesson,files)
    print(f"PASS {width}px {name}, {count} clock edges, first {first}, consequence {consequence}, "
          "both logs, fixture ranges, answers and UVM source",flush=True)


def navigation(page, base, cases):
    navigate(page,base,"source")
    page.locator('[data-action="topic:3"]').click()
    rows = page.locator('.lessonrow[href*="uvm-tap-"]').evaluate_all("es=>es.map(e=>e.hash)")
    assert set(rows) == {"#/lesson/"+c["lesson"] for c in cases}
    navigate(page,base,"lesson/job-tap-review")
    links = page.locator('#main .article a[href*="practice/tap-"]').evaluate_all("es=>es.map(e=>e.hash)")
    assert set(links) == {"#/practice/"+name for name in CASES}


def damaged(browser, base, cases, files, errors):
    page = browser.new_page(viewport={"width":320, "height":850})
    page.on("pageerror",lambda e:errors.append(str(e)))
    replacements = {}
    def corrupt(route):
        if route.request.url in replacements:
            route.fulfill(json={"text":replacements[route.request.url]})
        else:
            route.continue_()
    page.route("**/api/text/**",corrupt)
    count = 0
    for case in cases:
        name = case["id"]
        fields = ("logKey","faultLogKey","fixtureKey","key")
        for k in fields:
            key = case[k]
            original = files[key].read_text(encoding="utf8")
            needle = {"fixtureKey":"class tap_test","key":CASES[name][-1]}.get(k,"TAP_PIN ns=15 ")
            assert needle in original
            replacements.clear()
            replacements[base+"/api/text/"+key] = original.replace(needle,needle+"0",1)
            navigate(page,base,"practice/"+name)
            expect(page.locator("#tapLab")).to_have_attribute("data-state","error")
            expect(page.locator("#tapLab [role=alert]")).to_be_visible()
            assert not page.locator("#tapLab button,#tapCompare,#tapRaw").count()
            fit(page)
            count += 1
    replacements.clear()
    navigate(page,base,"practice/"+cases[0]["id"])
    expect(page.locator("#tapLab")).to_have_attribute("data-state","ready")
    page.close()
    print(f"PASS {count} independent fixture, source, normal and fault evidence corruptions and recovery",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path,help="Optional screenshot directory")
    args = parser.parse_args()
    db, files = server.library()
    cases = [row for row in db["exercises"] if row["runner"] == "taplab"]
    lessons = {row["id"]:row for row in db["source"]}
    assert len(cases)==3 and {c["id"] for c in cases}==set(CASES)
    logs = {c["id"]:replay(c,files) for c in cases}
    errors, blocked = [], []
    class ReadOnly(server.App):
        def do_POST(self):
            blocked.append(self.path)
            self.reply({"error":"Read only"},405)

        def log_message(self, fmt, *items):
            if len(items)>1 and str(items[1]).startswith(("4","5")):
                super().log_message(fmt,*items)
    with tempfile.TemporaryDirectory(prefix="ic-tap-ui-") as temp, server.make_server(0,Path(temp)) as srv:
        srv.RequestHandlerClass = ReadOnly
        base = f"http://127.0.0.1:{srv.server_port}"
        worker = threading.Thread(target=srv.serve_forever,daemon=True)
        worker.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome")
                for width in (320,390,1440):
                    page = browser.new_page(viewport={"width":width,"height":900})
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.set_default_timeout(12000)
                    if width == 390:
                        navigate(page,base,"home")
                        page.get_by_role("button", name="深色模式").click()
                    for case in cases:
                        verify_page(page,base,case,files,logs[case["id"]],lessons[case["lesson"]],width,args.shots)
                    navigation(page,base,cases)
                    page.close()
                damaged(browser,base,cases,files,errors)
                assert not blocked and not errors and not srv.batches.history(), (blocked,errors)
                browser.close()
        finally:
            srv.shutdown()
            worker.join(5)
    print("PASS observation path UI, source topic, job review and no simulation requests",flush=True)


if __name__ == "__main__":
    main()
