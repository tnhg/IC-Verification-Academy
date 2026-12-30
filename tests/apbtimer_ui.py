"""Offline interaction and evidence checks for the APB timer widget."""
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOTS = ROOT/'output/playwright'
SHOTS.mkdir(parents=True,exist_ok=True)
WEB = ROOT / "web"
LAB = ROOT / "labs/apbtimer"
good, fault = [(LAB / "logs" / name).read_text(encoding="utf8")
               for name in ("apbtimer.log", "apbtimer.fault.log")]
original = good.splitlines(), fault.splitlines()
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/apbtimer.css">
<div id="shell"><main id="main"><div class="reading"><div class="readMain"><section class="article card"></section></div></div></main></div>
<script type="module">
import {timerWidget} from './apbtimer.js'
import icons from './icons.js'
const ic=(name,size)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85">'+icons[name]+'</svg>'
const esc=value=>String(value).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
const text=async key=>(await fetch('/'+key)).text()
const a=document.querySelector('.article')
const project={id:'apbtimer',logKey:'normal',files:[{path:'logs/apbtimer.fault.log',key:'fault'}]}
window.restart=(override={})=>{a.innerHTML=timerWidget({...project,...override},{text,esc,ic})}
window.remount=()=>{
  let release
  const stalled=new Promise(resolve=>release=resolve)
  a.innerHTML=timerWidget(project,{ic,esc,text:async()=>{await stalled;return 'bad'}})
  requestAnimationFrame(()=>{window.restart();release()})
}
window.restart()
</script></html>"""


def check_lessons():
    def read(f):
        return json.loads(f.read_text(encoding="utf8"))
    chapters = read(ROOT / "content/lessons.json")
    lessons = [r for c in chapters for r in c["lessons"] if r.get("project")=="apbtimer"]
    assert [l["id"] for l in lessons] == ["timer-reload", "timer-w1c"]
    for row, chapter in zip(lessons, (chapters[0], chapters[2])):
        assert row in chapter["lessons"]
        example = next(l for l in chapter["lessons"] if l.get("project")=="nmea" or l["id"] in ("light-count","ttt-monitor"))
        assert row.keys() == example.keys() and row["project"] == "apbtimer"
        assert row["quiz"].keys() == example["quiz"].keys()
        assert all(b.keys() == example["body"][0].keys() for b in row["body"])
        assert row["url"].split("/tree/")[1] == original[0][0].split("@ ")[1]
        assert len(row["quiz"]["options"]) == 3 and row["quiz"]["answer"] == 1
    [case] = [c for c in read(ROOT / "content/debug.json") if c["project"]=="apbtimer"]
    assert case.keys() == read(ROOT / "content/debug.json")[0].keys()
    assert case["path"] == "labs/apbtimer/logs/apbtimer.fault.log"
    excerpts = [s[s.index("commit="):] for s in original[1] if re.match(r"TRACE tick=1[1-4] ", s)]
    assert excerpts == case["lines"] and len(excerpts) == 4
    assert [i for i, line in enumerate(excerpts)
            if "count=4->5" in line] == [case["answer"]]
    assert "COUNT_MISMATCH tick=14 expected=3 got=5" in fault and "DETECTED" in fault
    for f, anchors in {
        "timeline.sv": {51: "@(posedge clk)", 73: "#1;", 85: "COUNT_MISMATCH"},
        "vendor/apbtimer/rtl/bridge.sv": {60: "awvalid", 78: "IDLE"},
        "vendor/apbtimer/rtl/soc_top.sv": {35: "assign irq", 89: "offset == 0",
            91: "offset == 12", 98: "pending <= 1", 101: "count - 1"}
    }.items():
        lines = (LAB / f).read_text(encoding="utf8").splitlines()
        for n, text in anchors.items():
            assert text in lines[n - 1], (f, n, lines[n-1])
    print("Course schema, source references and first-error excerpts PASS")


def main():
    check_lessons()
    cases = {"normal": good, "fault": fault}
    assets = {"styles.css": WEB / "styles.css", "icons.js": WEB / "icons.js",
              "apbtimer.css": WEB / "apbtimer.css", "apbtimer.js": WEB / "apbtimer.js"}

    def serve(route):
        path = route.request.url.split("/")[-1]
        if path in assets:
            route.fulfill(path=assets[path], content_type="text/css" if path.endswith(".css") else "text/javascript")
        elif path in cases:
            route.fulfill(body=cases[path], content_type="text/plain")
        elif path == "":
            route.fulfill(body=PAGE, content_type="text/html")
        else:
            route.abort()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        pg = browser.new_page(viewport={"width": 1440, "height": 960})
        pg.set_default_timeout(4500)
        pg.route("**/*", serve)
        errors = []
        pg.on("pageerror", lambda e: errors.append(e))
        q = pg.locator
        host = q("#timerLab")

        def open_state(state="ready"):
            pg.goto("http://isolated.invalid/")
            q("#timerLab[data-state=" + state + "]").wait_for()

        def fit():
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            off = host.evaluate("""n=>Array.from(n.querySelectorAll('*')).filter(
              e=>e.clientWidth && e.scrollWidth > e.clientWidth + 2).map(
              e=>[e.className,e.tagName,e.scrollWidth,e.clientWidth])""")
            assert not off, off

        def grab(name):
            host.screenshot(path=str(SHOTS / (name + ".png")))

        def jump(n):
            q(f'[data-timer-tick="{n}"]').click()
            assert host.get_attribute("data-tick") == str(n)

        def answer(n):
            q(f'[data-timer-answer="{n}"]').click()

        def reg(name):
            return q(f'[data-field="{name}"] b').inner_text()

        def verify_rows(n):
            codes = q(".atRaw code").all_text_contents()
            heads = q(".atRaw b").all_text_contents()
            assert len(codes) == len(heads) == (2 if n < 14 else 3 if n == 14 else 1)
            for j, (lbl, src) in enumerate(zip(heads, codes)):
                name, pos = re.fullmatch(r"(.*) 第 (\d+) 行", lbl).groups()
                assert name == ("apbtimer.fault.log" if j else "apbtimer.log")
                assert original[int(j > 0)][int(pos)-1] == src
                if j < 2:
                    assert src.startswith(f"TRACE tick={n} ")
            for field in ("count", "reload", "run", "pending", "irq"):
                assert field + "=" + reg(field).replace(" → ", "->") in codes[0]
            for signal in q(".atSignal span,.atWrite b").all_text_contents():
                assert " " + signal + " " in codes[0]
            if n == 14:
                assert codes[-1] == "FATAL: timeline.sv:85: COUNT_MISMATCH tick=14 expected=3 got=5"

        for w in (1440, 360, 320):
            pg.set_viewport_size({"width": w, "height": 920})
            open_state()
            assert host.get_attribute("data-tick") == "11"
            assert q("#timerScene option").count() == 31
            assert q("#timerCompare").is_hidden() and q("#timerAsk").is_hidden()
            assert "aw=1" in q("#timerBus").inner_text() and "commit=0" in q("#timerBus").inner_text()
            for tick in [12, 13]:
                q("#timerNext").click()
                assert host.get_attribute("data-tick") == str(tick)
                assert "commit=0" in q("#timerBus").inner_text()
            assert "sel=1" in q("#timerBus").inner_text() and "en=0" in q("#timerBus").inner_text()
            q("#timerPrev").click()
            assert host.get_attribute("data-tick") == "12"
            for tick, key, wrong, right in [(14, "count", 5, 3), (17, "count", 0, 5),
                                          (22, "pending", 0, 1), (28, "pending", 1, 0)]:
                jump(tick)
                assert host.get_attribute("data-predict") == "open"
                assert reg(key).endswith(" → ?")
                if key == "pending":
                    assert reg("irq").endswith(" → ?")
                assert q("#timerLog").is_hidden() and q(".atRaw code").count() == 0
                assert q("#timerCompare").is_hidden() and q("#timerResult").is_hidden()
                answer(wrong)
                assert "再想一想" in q("#timerHint").inner_text()
                assert reg(key).endswith(" → ?")
                fit()
                if w == 320 and tick == 22:
                    grab("hint-320")
                answer(right)
                assert q("#timerAsk").is_hidden() and q("#timerLog").is_visible()
                assert "答对了" in q("#timerResult").inner_text()
                assert reg(key).endswith(" → " + str(right))
                assert host.get_attribute("data-fault") == ("mismatch" if tick == 14 else "stopped")
                if tick == 14:
                    assert reg("reload") == "8 → 5"
                    assert q("#timerCompare b").all_text_contents() == ["4 → 3", "4 → 5"]
                    if w != 360:
                        grab("fault-" + str(w))
                fit()
                q("#timerRetry").click()
                assert reg(key).endswith(" → ?") and q("#timerResult").is_hidden()
                q("#timerReveal").click()
                assert reg(key).endswith(" → " + str(right))
                assert "答对了" not in q("#timerResult").inner_text()
            q("#timerScene").select_option("0")
            assert q("#timerPrev").is_disabled()
            q("#timerLog summary").click()
            for n in range(31):
                if n:
                    q("#timerNext").click()
                assert host.get_attribute("data-tick") == str(n)
                verify_rows(n)
                if n > 14:
                    assert "当前仅有原版记录" in q("#timerResult").inner_text()
                fit()
            assert q("#timerNext").is_disabled()
            q("#timerLog summary").click()
            pg.reload()
            q('#timerLab[data-state=ready][data-tick="11"]').wait_for()
            jump(14)
            assert host.get_attribute("data-predict") == "open"
            jump(11)
            q("#timerDiff").click()
            assert host.get_attribute("data-fault") == "mismatch"
            if w == 360:
                pg.evaluate("document.documentElement.classList.add('dark')")
                q("#timerLog summary").click()
                fit()
                grab("log-dark-360")
            pg.evaluate("window.remount()")
            q('#timerLab[data-state=ready][data-tick="11"]').wait_for()
            assert pg.evaluate("window.restart({id:'different'}); document.querySelector('.article').innerHTML") == ""
            pg.evaluate("window.restart({files:[]})")
            q("#timerLab[data-state=error]").wait_for()
            print(w, "PASS including all original line references")
        cases.update(normal=good.replace("\n", "\r\n"), fault=fault.rstrip("\n"))
        open_state()
        q("#timerDiff").click()
        verify_rows(14)
        corrupt = [(fault, good), (good, good), (fault, fault), ("", fault), (good, "")]
        for a, b in [
            ("tick=16 ", "tick=17 "), ("aw=1", "aw=0"), ("axstrb=f", "axstrb=1"),
            ("sel=1", "sel=0"), ("ready=1", "ready=0"), ("commit=1", "commit=0"),
            ("count=4->3", "count=4->5"), ("pending=1->0", "pending=1->1"),
            ("irq=1->0", "irq=1->1"), ("TRACE tick=30", "TRACE tick=31"),
            ("expiry=17,22,27", "expiry=17,23,27"), ("PASS apbtimer", "FAIL apbtimer"),
            ("$ vvp -N timeline.vvp", "$ vvp timeline.vvp"), ("d8a7f568", "deadbeef"),
            ("EXIT 0\n\n$ vvp -N timeline", "EXIT 1\n\n$ vvp -N timeline"),
            ("TRACE tick=18", "FATAL: timeline.sv:85: error\nTRACE tick=18")
        ]:
            corrupt.append((good.replace(a, b, 1), fault))
        for a, b in [
            ("Scratch only:", "No fault:"), ("count=4->5", "count=4->3"),
            ("expected=3 got=5", "expected=3 got=4"), ("Time: 166000", "Time: 156000"),
            ("EXIT 1", "EXIT 0"), ("DETECTED", "PASS"), ("FATAL: timeline.sv:85", "FATAL: timeline.sv:88"),
            ("FATAL:", original[1][-5] + "\nFATAL:"), ("tick=12 ", "tick=11 ")
        ]:
            corrupt.append((good, fault.replace(a, b, 1)))
        for i, (normal, bad) in enumerate(corrupt):
            assert (normal, bad) != (good, fault), i
            cases.update(normal=normal, fault=bad)
            open_state("error")
            assert q("#timerScene").count() == 0 and q("#timerLab [role=alert]").is_visible()
        print("Damaged or missing transcripts rejected:", len(corrupt))
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
