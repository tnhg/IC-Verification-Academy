"""Read-only browser tests for CreditBridge, with independent replay of both datasets.

Run python tests/credit_ui.py for a temporary read-only server, or add --port 38180
to use an already running site. No simulation, progress import or user profile is used.
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


sys.dont_write_bytecode = True
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "server.py").is_file())
LAB = ROOT / "labs" / "credit"
FILES = ("credit.log", "credit.fault.log", "uvm-reset.log")
LESSONS = ("credit-queue", "credit-return")
ROUTES = ("project/credit", *("lesson/"+name for name in LESSONS))
NO_DATA = "00000000/0/0"
REASON = "BEAT_MISMATCH tick=9 expected=000000b2/7/1 actual=000000c2/1/1"


@contextmanager
def service(port):
    if port is not None:
        yield "http://127.0.0.1:" + str(port)
        return
    sys.path.insert(0, str(ROOT))
    import server

    class ReadOnly(server.App):
        def do_POST(self):
            self.reply({"error": "GET only in this test"}, 405)

        def log_message(self, fmt, *args):
            if len(args) > 1 and str(args[1]).startswith(("4", "5")):
                super().log_message(fmt, *args)

    with tempfile.TemporaryDirectory(prefix="ic-credit-ui-") as temp:
        with server.make_server(0, Path(temp)) as httpd:
            httpd.RequestHandlerClass = ReadOnly
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{httpd.server_port}"
            finally:
                httpd.shutdown()
                thread.join(5)


def replay(log, failed):
    """Use only the stimuli to compute legal transfer, old head, new head and credit."""
    records = [s for s in log.splitlines() if s.startswith(("TRACE ", "AFTER "))]
    assert len(records) == (19 if failed else 40)
    n_in = n_out = dropped = swaps = stalls = paired = credits = 0
    queue, snapshots = [], []
    for n in range(10 if failed else 20):
        line = records[2*n]
        assert line.startswith(f"TRACE tick={n} ")
        pin = dict(token.split("=") for token in line.split()[1:])
        reset, valid, ret = [int(pin[field]) for field in ("rst", "valid", "ret")]
        level = len(queue)
        ready = level < 3 or credits > 0
        take = not reset and valid and ready
        send = not reset and level > 0 and credits > 0
        for field, want in (("level", level), ("credits", credits), ("push", int(take)),
                            ("send", int(send)), ("ready", int(ready))):
            assert int(pin[field]) == want, (n, field, pin[field], want)
        expected = queue[0] if send else NO_DATA
        if failed and n == 9:
            assert expected == "000000b2/7/1" and pin["out"] == "000000c2/1/1"
            assert "[95] %Fatal: probe.sv:56:" in log
            assert "EXIT 1\nDETECTED credit | AFTER tick=8 | "+REASON in log
            snapshots.append((line, None))
            break
        assert pin["out"] == expected
        if reset:
            dropped += level
            queue.clear()
            credits = 2
        else:
            swaps += int(take and send and level == 3)
            stalls += int(valid and not ready)
            paired += int(send and ret)
            if send:
                n_out += 1
                queue.pop(0)
            if take:
                n_in += 1
                queue.append(pin["in"])
            credits += ret - int(send)
        assert 0 <= credits <= 2 and n_in - n_out - dropped == len(queue)
        visible = bool(credits and queue)
        head = queue[0] if visible else NO_DATA
        if failed and n == 8:
            assert queue == ["000000b2/7/1","000000c1/f/0","000000c2/1/1"]
            head = queue[-1]  # A frozen read pointer exposes the new tail.
        after = f"AFTER tick={n} credits={credits} level={len(queue)} link={int(visible)} head={head}"
        assert records[2*n+1] == after
        snapshots.append((line, after))
    if not failed:
        assert (n_in,n_out,dropped,swaps,stalls,paired) == (8,7,1,1,2,2)
        assert not queue and credits == 2
        assert "EXIT 0\nPASS credit | 14 directed scenarios | 4 profiles 180328 cycles" in log
    return snapshots


def reset_model(log):
    """SB_INPUT logs after push. SB_OUTPUT logs before pop. Resets discard pending data."""
    queue, discarded, state = [], [], {}
    received = sent = 0
    for line in log.splitlines():
        match = re.search(r" @ (\d+): .+ \[SB_(INPUT|OUTPUT|RESET)\] (.*)", line)
        if not match:
            continue
        t, event, info = match.groups()
        n = int(t)
        if event == "RESET":
            assert info == "reset at " + t
            discarded.extend((n,*x) for x in queue)
            queue.clear()
        else:
            sample = dict(part.split("=") for part in info.split())
            assert sample["t"] == t
            item = (sample["data"], sample["last"])
            if event == "INPUT":
                queue.append(item)
                received += 1
            assert len(queue) == int(sample["q"])
            if event == "OUTPUT":
                assert queue.pop(0) == item
                sent += 1
        state[n] = [s[0].upper() for s in queue]
    assert (received,sent,queue,discarded) == (11,10,[],[(55,"a0000002","0")])
    assert state[45] == ["A0000002"] and state[55] == []
    assert state[85] == ["A0000003"] and state[95] == []
    assert "accepted_inputs=11 observed_outputs=10 pending=0" in log
    assert "$finish at 275ps" in log and "$finish at 275ns" not in log
    return state


def evidence(base):
    def fetch(url):
        with urlopen(url,timeout=30) as result:
            return json.load(result)
    library = fetch(base+"/api/library")
    [p] = [x for x in library["projects"] if x["id"] == "credit"]
    mapping = {x["path"]:x["key"] for x in p["files"]}
    keys = [p["logKey"], *(mapping["logs/"+f] for f in FILES[1:])]
    urls = [base+"/api/text/"+k for k in keys]
    assert len(set(urls)) == 3
    logs = [(LAB/"logs"/name).read_text(encoding="utf8") for name in FILES]
    assert [fetch(url)["text"] for url in urls] == logs
    [case] = [f for f in library["faults"] if f["project"] == "credit"]
    assert case["key"] == keys[1] and case["answer"] == 2
    for name in LESSONS:
        [lesson] = [item for c in library["chapters"] for item in c["lessons"] if item["id"] == name]
        assert lesson["project"] == p["id"]
        assert lesson["url"] == p["repo"] + "/tree/" + p["commit"]
    good, bad = replay(logs[0], False), replay(logs[1], True)
    assert good[:8] == bad[:8] and good[8][0] == bad[8][0]
    assert good[8][1] != bad[8][1]
    assert case["lines"] == [bad[7][1], *bad[8], bad[9][0]]
    timepoints = reset_model(logs[2])
    print("PASS exact three artifacts, both credit models, reset queue and debug anchors",flush=True)
    return urls, logs, (good,bad), timepoints


def damaged(logs):
    for k in range(3):
        yield f"{FILES[k]} blank", {k:""}
        yield f"{FILES[k]} truncated", {k:logs[k][:-140]}
    yield "swapped", {0:logs[1],1:logs[0]}
    yield "normal substituted for fault", {1:logs[0]}
    for idx, old, new in [
        (0,"AFTER tick=8 credits=1 level=3 link=1 head=000000b2/7/1",
           "AFTER tick=8 credits=1 level=3 link=1 head=000000c2/1/1"),
        (0,"tick=7 rst=0 valid=1 ready=0","tick=7 rst=0 valid=1 ready=1"),
        (0,"tick=15 rst=1","tick=15 rst=0"),
        (0,"180328 cycles","180329 cycles"),
        (0,"TRACE tick=10 ","TRACE tick=9 "),
        (1,"AFTER tick=8 credits=1 level=3 link=1 head=000000c2/1/1",
           "AFTER tick=8 credits=1 level=3 link=1 head=000000b2/7/1"),
        (1,"out=000000c2/1/1 level=3","out=000000b2/7/1 level=3"),
        (1,"[95] %Fatal", "AFTER tick=9 credits=0 level=2 link=0 head=00000000/0/0\n[95] %Fatal"),
        (1,"EXIT 1\nDETECTED","EXIT 0\nDETECTED"),
        (2,"t=45 data=a0000002 last=0 q=2","t=45 data=a0000002 last=0 q=1"),
        (2,"t=45 data=a0000001 last=0 q=2","t=45 data=a0000001 last=0 q=1"),
        (2,"reset at 55","reset at 65"),
        (2,"t=85 data=a0000003","t=85 data=a0000002"),
        (2,"pending=0","pending=1"),
        (2,"$finish at 275ps","$finish at 275ns"),
    ]:
        assert old in logs[idx], old
        yield old, {idx:logs[idx].replace(old,new,1)}


def tick(page, n, mode="normal"):
    box = page.locator("#creditLab")
    expect(box).to_have_attribute("data-state","ready")
    expect(box).to_have_attribute("data-mode",mode)
    expect(box).to_have_attribute("data-tick",str(n))
    assert page.locator("#creditPrev").is_disabled() == (n == 0)
    assert page.locator("#creditNext").is_disabled() == (n == (9 if mode == "fault" else 19))


def visible(page, selector):
    target = page.locator(selector)
    for _ in range(5):
        parents = target.locator("xpath=ancestor::details[not(@open)]")
        if not parents.count():
            break
        parents.first.locator(":scope > summary").click()
    expect(target).to_be_visible()
    return target


def wait(page, route, state="ready"):
    selector = f'#main[data-route="{route}"] #creditLab[data-state="{state}"]'
    page.locator(selector).wait_for(timeout=12000)
    assert page.locator("#creditLab").count() == 1
    if state == "ready":
        tick(page, 0)
    elif state == "error":
        expect(page.locator("#creditLab [role=alert]")).to_be_visible()
        assert not page.locator("#creditLab button,#creditLab input,[data-c-reset],#creditNext").count()


def visit(page, base, route=ROUTES[0], state="ready"):
    url = base+"/#/"+route
    if page.url == url:
        page.reload()
    else:
        page.goto(url)
    wait(page, route, state)


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), page.viewport_size
    clipped = page.locator("#creditLab").evaluate("""node=>[...node.querySelectorAll('*')].filter(
       x=>x.clientWidth>1 && x.scrollWidth>x.clientWidth+2 &&
       !['auto','scroll'].includes(getComputedStyle(x).overflowX) && !x.closest('pre')
    ).map(x=>[x.tagName,x.id,x.className,x.scrollWidth,x.clientWidth])""")
    assert not clipped, (page.viewport_size,clipped)


def reset_walk(page, reset, snapshots, shots=None):
    view = page.locator("#creditMatrix")
    first = visible(page, '[data-c-reset="45"]')
    first.click()
    expect(view).to_contain_text("710")
    expect(view).to_contain_text("275 ps")
    visible(page, "#creditResetRaw")
    assert not re.search(r"(?:45|55|85|95|275)\s*ns\b", view.inner_text())
    notes = {}
    for t in (25,35,45,55,85,95,275):
        prior = max(x for x in snapshots if x < t)
        before = snapshots[prior] or ["空"]
        after = snapshots.get(t) or ["空"]
        lines = [s for s in reset.splitlines() if f" @ {t}: " in s and "[SB_" in s]
        page.locator(f'[data-c-reset="{t}"]').click()
        expect(page.locator("#creditMatrix [aria-pressed=true]")).to_have_attribute("data-c-reset",str(t))
        assert page.locator("#creditResetRaw").text_content().splitlines() == lines
        assert page.locator("#creditResetNote .cbReset b").inner_text().split() == [*before,"→",*after]
        notes[t] = page.locator("#creditResetNote").inner_text().upper()
        tick(page,9,"fault")
        fit(page)
        if shots and t in (55,275) and page.viewport_size["width"] == 390:
            view.screenshot(path=str(shots/f"credit-reset-t{t}-390.png"))
    assert "A0000002" in notes[45] and "A0000002" in notes[55], notes
    assert "复位" in notes[55] or "清空" in notes[55]
    assert "A0000003" in notes[85] and "A0000003" in notes[95]
    assert "Q=2" in notes[45] and all(str(n) in notes[275] for n in (11,10,1,0))
    first.click()


SWEEP = """root => {
  const q=s=>root.querySelector(s)
  const fields=(r,s,f)=>[...r.querySelectorAll(s)].map(f)
  const range=q('#creditRange')
  const values=[]
  for (let n=0;n<=Number(range.max);n++) {
    range.value=n
    range.dispatchEvent(new Event('input',{bubbles:true}))
    values.push({
      n:Number(root.dataset.tick),mode:root.dataset.mode,raw:q('#creditRaw').textContent,
      queues:fields(root,'.cbAccount',box=>fields(box,'.cbToken',b=>b.title)),
      counts:fields(root,'.cbBalance',box=>box.querySelectorAll('.on').length),
      compare:fields(root,'.cbCompare b',box=>box.textContent),bad:!!q('.cbCompare.cbRed'),
      pins:fields(root,'.cbPins span',box=>box.textContent),
      halt:q('#creditHalt')?.textContent||null
    })
  }
  return values
}"""


def compare_all(page, records, logs):
    host = page.locator("#creditLab")
    expected, queue = [], []
    for line, after in records[0]:
        pin = dict(v.split("=") for v in line.split()[1:])
        out = dict(v.split("=") for v in after.split()[1:])
        old = queue.copy()
        if pin["rst"] == "1":
            queue.clear()
        else:
            if pin["send"] == "1":
                queue.pop(0)
            if pin["push"] == "1":
                queue.append(pin["in"])
        expected.append(([old,queue.copy()],[int(pin["credits"]),int(out["credits"])],out["head"]))
    for mode, rows in zip(("normal","fault"),records):
        if mode == "fault":
            page.locator("#creditFault").click()
            tick(page,9,mode)
            assert page.locator('[data-c-tick="15"]').is_disabled()
        got = host.evaluate(SWEEP)
        assert len(got) == len(rows)
        for n, (d,(line,after)) in enumerate(zip(got,rows)):
            assert d["n"] == n and d["mode"] == mode
            pin = dict(v.split("=") for v in line.split()[1:])
            assert d["pins"] == [k+" "+pin[k] for k in ("rst","valid","ready","ret")]
            queues, counts, head = expected[n]
            assert d["queues"] == queues and d["counts"] == counts, (n,d,queues,counts)
            if after:
                assert d["halt"] is None and d["raw"] == line + "\n" + after
                actual = after.split("head=")[1]
            else:
                assert mode == "fault" and n == 9
                fatal = next(s for s in logs[1].splitlines() if "%Fatal:" in s)
                assert d["raw"] == line + "\n" + fatal and d["halt"] == fatal
                head, actual = "000000b2/7/1", "000000c2/1/1"
            assert d["compare"] == ["—" if v == NO_DATA else v[6:].upper() for v in (head,actual)]
            assert d["bad"] == (head != actual)
        tick(page,len(rows)-1,mode)
    page.locator("#creditNormal").click()
    tick(page,9)


def interact(page, base, width, logs, records, timepoints, shots):
    page.set_viewport_size({"width":width,"height":880})
    visit(page,base)
    if width == 390:
        page.get_by_role("button", name="深色模式").click()
    find = page.locator
    fit(page)
    find("#creditNext").click()
    tick(page,1)
    find("#creditPrev").click()
    tick(page,0)
    compare_all(page, records, logs)
    visible(page,'[data-c-tick="7"]').click()
    tick(page,7)
    find("#creditDiff").click()
    tick(page,8,"fault")
    if width < 640:
        tops = find(".cbModes button").evaluate_all("els=>els.map(x=>x.offsetTop)")
        assert len(tops) == 4 and tops[0] == tops[1] < tops[2] == tops[3], tops
    assert find(".cbPanel > small > span").all_text_contents() == [
        "队列 3 + 1 − 1 = 3", "额度 1 + 1 − 1 = 1"]
    for code in ("B2","C2"):
        expect(find("#creditExplain")).to_contain_text(code)
    assert find("#creditRaw").text_content() == "\n".join(records[1][8])
    assert find("#creditHalt").is_hidden()
    fit(page)
    if shots:
        shots.mkdir(parents=True,exist_ok=True)
        find("#creditLab").screenshot(path=str(shots/f"credit-diff-{width}.png"))
    find("#creditNormal").click()
    tick(page,8)
    find("#creditFail").click()
    tick(page,9,"fault")
    expect(find("#creditHalt")).to_contain_text("BEAT_MISMATCH")
    expect(find("#creditNext")).to_be_disabled()
    visible(page,"#creditRaw")
    assert "AFTER tick=9" not in find("#creditRaw").inner_text()
    fit(page)
    reset_walk(page,logs[2],timepoints,shots)
    if shots:
        find("#creditMatrix").screenshot(path=str(shots/f"credit-reset-{width}.png"))
    find("#creditNormal").click()
    tick(page,9)
    find("#creditNext").click()
    tick(page,10)
    for route in ROUTES[1:]:
        visit(page,base,route)
        find("#creditDiff").click()
        tick(page,8,"fault")
        fit(page)
        find("#creditFail").click()
        tick(page,9,"fault")
        expect(find("#creditHalt")).to_contain_text("BEAT_MISMATCH")
    if width == 390:
        page.get_by_role("button",name="浅色模式").click()
    print(f"PASS {width}px project + 2 lessons, 20 normal + 10 fault edges,"
          " seed 710 at 7 timestamps including 275 ps", flush=True)


def check_debug(page, base, fault, rows):
    page.goto(base+"/#/debug/credit")
    page.locator('#main[data-route="debug/credit"] .evidence').wait_for()
    assert not page.locator("#creditLab").count()
    assert page.locator(".evidence code").all_text_contents() == [rows[7][1], *rows[8], rows[9][0]]
    for i, outcome in ((3,"bad"),(2,"right")):
        page.locator(f'[data-action="evidence:{i}"]').click()
        page.locator(f"#finding .{outcome}").wait_for()
    page.locator('[data-action="debugLog"]').click()
    expect(page.locator("#dialog .log")).to_be_visible()
    assert page.locator("#dialog .log").text_content().strip() == fault.strip()
    page.keyboard.press("Escape")
    page.locator('#finding a[href="#/project/credit"]').click()
    wait(page,ROUTES[0])
    print("PASS earliest mismatch after tick 8, failure before tick 9 completion",flush=True)


def run(base, shots=None):
    urls, logs, records, timepoints = evidence(base)
    failures, seen, substitutes = [], set(), {}

    def intercept(route):
        req = route.request
        if req.method != "GET":
            failures.append((req.method,req.url))
            route.abort()
            return
        seen.add(req.url)
        if req.url in substitutes:
            route.fulfill(json={"text":substitutes[req.url]})
        else:
            route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        context = browser.new_context()
        try:
            page = context.new_page()
            page.set_default_timeout(12000)
            page.on("pageerror",lambda e: failures.append(str(e)))
            page.route("**/*",intercept)
            for width in (320,390,1440):
                interact(page,base,width,logs,records,timepoints,shots)
            assert set(urls) <= seen
            check_debug(page,base,logs[1],records[1])
            held = []
            page.route(urls[1],lambda r:held.append(r),times=1)
            with page.expect_request(urls[1]):
                page.goto(base+"/#/"+ROUTES[1])
            wait(page,ROUTES[1],"loading")
            visit(page,base,ROUTES[2])
            held.pop().fulfill(json={"text":"stale"})
            page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
            wait(page,ROUTES[2])
            substitutes.update({url:body.replace("\n","\r\n") for url,body in zip(urls,logs)})
            visit(page,base)
            for i,(label,replacements) in enumerate(damaged(logs),1):
                substitutes.clear()
                substitutes.update({urls[k]:v for k,v in replacements.items()})
                try:
                    visit(page,base,ROUTES[1+i%2],"error")
                except Exception as ex:
                    raise AssertionError(f"Expected a closed failure on {i}: {label!r}") from ex
            substitutes.clear()
            visit(page,base)
            assert not failures, failures
            print(f"PASS stale request isolation, CRLF, {i} rejected corrupt inputs and recovery",flush=True)
        finally:
            context.close()
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,help="Use an existing local server instead of a temporary one")
    parser.add_argument("--shots",type=Path,help="Optional directory for timeline and reset screenshots")
    opts = parser.parse_args()
    with service(opts.port) as base:
        run(base,opts.shots)


if __name__ == "__main__":
    main()
