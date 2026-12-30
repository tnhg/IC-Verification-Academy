"""Exercise the router replay on an ephemeral local CourseServer with Chrome.
All pages and assets come from the app. Only negative probes override log text.
"""
import json
import re
import sys
import tempfile
import threading
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "server.py").is_file())
sys.path.insert(0, str(ROOT))
import server

LAB = ROOT / "labs/router2"
SHOTS = ROOT / "output/playwright"
good, fault = [(LAB / "logs" / name).read_text(encoding="utf8")
               for name in ("router2.log", "router2.fault.log")]
original = good.splitlines(), fault.splitlines()


class ReadOnly(server.App):
    def do_POST(self):
        self.reply({"error": "GET only in UI checks"}, 405)

    def log_message(self, fmt, *args):
        if len(args) > 1 and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)


def check_lessons(base):
    def get(path):
        with urlopen(base + path, timeout=12) as res:
            assert res.status == 200
            return json.load(res)

    data = get("/api/library")
    [project] = [row for row in data["projects"] if row["id"] == "router2"]
    [bad_file] = [row for row in project["files"] if row["path"] == "logs/router2.fault.log"]
    paths = ["/api/text/" + key for key in [project["logKey"], bad_file["key"]]]
    assert [get(path)["text"] for path in paths] == [good, fault]
    chapters = data["chapters"]
    lessons = [lesson for c in chapters for lesson in c["lessons"]
               if lesson["id"] in ("router-slots", "router-hold")]
    source = json.loads((LAB / "source.json").read_text(encoding="utf8"))
    assert source["commit"] == project["commit"]
    assert [l["id"] for l in lessons] == ["router-slots", "router-hold"]
    for row, chapter in zip(lessons, (chapters[0], chapters[2])):
        assert row in chapter["lessons"]
        example = next(l for l in chapter["lessons"] if l.get("project") == "apbtimer")
        assert row.keys() == example.keys() and row["project"] == "router2"
        assert row["quiz"].keys() == example["quiz"].keys()
        assert all(b.keys() == example["body"][0].keys() for b in row["body"])
        assert row["url"] == source["repo"] + "/tree/" + source["commit"] + "/sim"
        assert len(row["quiz"]["options"]) == 3 and 0 <= row["quiz"]["answer"] < 3
    [case] = [f for f in data["faults"] if f["project"] == "router2"]
    assert case.keys() == data["faults"][0].keys()
    assert case["key"] == bad_file["key"]
    assert case["path"] == "labs/router2/logs/router2.fault.log"
    excerpts = [s[6:] for s in original[1] if re.match(r"TRACE tick=[1-4] ", s)]
    assert excerpts == case["lines"] and len(excerpts) == 4
    normal = [s[6:] for s in original[0] if re.match(r"TRACE tick=[1-4] ", s)]
    assert next(i for i, pair in enumerate(zip(excerpts, normal)) if pair[0] != pair[1]) == case["answer"] == 2
    assert "HOLD_BROKEN tick=4 out=0 expected=a001 got=b001" in fault
    for f, anchors in {
        "timeline.sv": {39: "if (held", 41: "HOLD_BROKEN", 46: "held=", 52: "@(posedge clk)",
                        63: "b1_pending=", 64: "b1_pending ? 3", 75: "$finish;"},
        "vendor/router2/sim/packet_router.sv": {25: "free_out =", 31: "grant[1] = 1'b0", 34: "in_ready =",
                                                 44: "for (int out", 54: "out_word[in_dest[src]]"},
        "vendor/router2/sim/sim_main.cpp": {99: "for (uint8_t out", 114: "got.src !=", 125: "push_back"}
    }.items():
        lines = (LAB / f).read_text(encoding="utf8").splitlines()
        for n, text in anchors.items():
            assert text in lines[n - 1], (f, n, lines[n-1])
    print("Course schema, source references and first-error excerpts PASS")
    return paths, lessons, case


def run_browser(base):
    paths, lessons, case = check_lessons(base)
    normal_url, fault_url = (base + path for path in paths)
    overrides = {}
    observed = set()
    errors = []

    def guard(route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(base + "/"):
            errors.append((req.method, req.url))
            route.abort()
        elif req.url in overrides:
            route.fulfill(json={"text": overrides[req.url]})
        else:
            observed.add(req.url)
            route.continue_()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        pg = browser.new_page(viewport={"width": 1440, "height": 960})
        pg.set_default_timeout(8000)
        pg.route("**/*", guard)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
        q = pg.locator
        host = q("#routerLab")

        def wait_page(path, state="ready"):
            main = q(f'#main[data-route="{path}"]')
            main.locator(f'#routerLab[data-state="{state}"]').wait_for()
            assert host.count() == 1
            if state == "ready":
                assert host.evaluate("n=>getComputedStyle(n).containerType") == "inline-size"
                assert host.get_attribute("data-tick") == "1"
                assert host.get_attribute("data-mode") == "normal"

        def visit(path="project/router2", state="ready"):
            url = base + "/#/" + path
            if pg.url == url:
                pg.reload()
            else:
                pg.goto(url)
            wait_page(path, state)

        def fit():
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            off = host.evaluate("""n=>Array.from(n.querySelectorAll('*')).filter(
              e=>e.clientWidth && e.scrollWidth > e.clientWidth + 2).map(
              e=>[e.className,e.tagName,e.scrollWidth,e.clientWidth])""")
            assert not off, off

        def grab(name):
            if Path(__file__).resolve().parent.name == "tests":
                SHOTS.mkdir(exist_ok=True, parents=True)
                host.screenshot(path=str(SHOTS / ("router-" + name + ".png")))

        def jump(n):
            q(f'[data-router-tick="{n}"]').click()
            assert host.get_attribute("data-tick") == str(n)


        def verify_rows(n, bad, total):
            codes = q(".rtRaw code").all_text_contents()
            heads = q(".rtRaw b").all_text_contents()
            assert len(codes) == len(heads) == (2 if n < 4 else 3 if n == 4 else 1)
            for j, (lbl, src) in enumerate(zip(heads, codes)):
                name, pos = re.fullmatch(r"(.*) 第 (\d+) 行", lbl).groups()
                assert name == ("router2.fault.log" if j else "router2.log")
                assert original[int(j > 0)][int(pos) - 1] == src
                if j < 2:
                    assert src.startswith(f"TRACE tick={n} ")
            if n == 4:
                assert "HOLD_BROKEN tick=4 out=0 expected=a001 got=b001" in codes[-1]
            base = dict(item.split("=") for item in codes[int(bad)].split()[1:])
            rows = q("#routerPorts .rtLane").evaluate_all("""rows=>rows.map(e=>[
              e.dataset.port,e.querySelector('.rtData b').textContent,e.querySelector('.rtData small').textContent,
              ...Array.from(e.querySelectorAll('.rtBit')).map(b=>b.textContent),e.querySelector('.rtAction').textContent])""")
            stopped = bad and n == 4
            assert len(rows) == 4
            for idx, row in enumerate(rows):
                lane = idx % 2
                p = "i" if idx < 2 else "o"
                name = p + str(lane)
                valid, ready = (base[p + sig][1 - lane] for sig in "vr")
                route = ("去 O" + base["dest"][1 - lane] if idx < 2 else "从 I" + base["src"][1 - lane])
                data, action = "—", "空"
                if valid == "1":
                    data = base[name].upper()
                    action = ("已停止" if stopped else
                              ("接收" if idx < 2 else "送出") if ready == "1" else
                              ("等待" if idx < 2 else "保持"))
                else:
                    route = ""
                assert row == [name.upper(), data, route, valid, ready, action], row
            if not stopped:
                total[0] += base["take"].count("1")
                total[1] += base["send"].count("1")
            assert q("#routerTotals").inner_text() == (
                f"截至第 {n-int(stopped)} 拍沿后，接收 {total[0]} 包，送出 {total[1]} 包。")
            assert q("#routerHalt").is_visible() == stopped
            assert host.get_attribute("data-mode") == ("fault" if bad else "normal")
            assert host.get_attribute("data-tick") == str(n)
            assert host.get_attribute("data-event") == (
                "normal-only" if n > 4 else "fatal" if n == 4 else "difference" if n == 3 else "match")
            if n > 4:
                assert q("#routerFault").is_disabled()
                assert "只有原版记录" in q("#routerCompare").inner_text()

        for w in (1440, 360, 320):
            pg.set_viewport_size({"width": w, "height": 920})
            visit()
            assert host.get_attribute("data-tick") == "1"
            assert q("#routerScene option").count() == 12
            assert q("#routerNormal").get_attribute("aria-pressed") == "true"
            if w == 360:
                grab("start-360")
            for n, solution in [(1, "A001"), (3, "A001"), (5, "B001")]:
                jump(n)
                assert host.get_attribute("data-predict") == "open"
                wrong = "A001" if solution == "B001" else "B001"
                q(f'[data-router-answer="{wrong}"]').click()
                assert "再试一次" in q("#routerHint").inner_text()
                fit()
                if w == 320 and n == 5:
                    grab("hint-320")
                q(f'[data-router-answer="{solution}"]').click()
                assert "预测正确" in q("#routerAsk").inner_text()
                assert host.get_attribute("data-predict") == "revealed"
                q("#routerRetry").click()
                assert host.get_attribute("data-predict") == "open"
                q(f'[data-router-answer="{solution}"]').click()
                q("#routerInspect").click()
                assert host.get_attribute("data-tick") == str(n + 1)
                assert q('[data-port="O0"] .rtData b').inner_text() == solution
                q("#routerPrev").click()
                assert host.get_attribute("data-tick") == str(n)
            q("#routerScene").select_option("0")
            assert q("#routerPrev").is_disabled()
            q("#routerLog summary").click()
            total = [0, 0]
            for n in range(12):
                if n:
                    q("#routerNext").click()
                verify_rows(n, False, total)
                fit()
            assert q("#routerNext").is_disabled() and total == [8, 8]
            q("#routerDiff").click()
            assert host.get_attribute("data-tick") == "3"
            assert "ir=10" in q("#routerCompare").inner_text()
            assert q('[data-port="I1"] .rtAction').inner_text() == "接收"
            q("#routerNormal").click()
            assert q('[data-port="I1"] .rtAction').inner_text() == "等待"
            q("#routerLog summary").click()
            q("#routerFault").click()
            if w != 360:
                grab("difference-" + str(w))
            q("#routerScene").select_option("0")
            q("#routerLog summary").click()
            total = [0, 0]
            for n in range(5):
                if n:
                    q("#routerNext").click()
                verify_rows(n, True, total)
                fit()
            assert total == [3, 1]
            assert q("#routerNext").is_disabled()
            assert q('[data-port="I1"] .rtAction').inner_text() == "空"
            assert q('[data-port="O0"] .rtData b').inner_text() == "B001"
            assert q('[data-port="I0"] .rtAction').inner_text() == "已停止"
            if w == 360:
                pg.evaluate("document.documentElement.classList.add('dark')")
                grab("log-dark-360")
            q("#routerLog summary").click()
            if w == 320:
                grab("halt-320")
            jump(5)
            assert host.get_attribute("data-mode") == "normal"
            assert q("#routerFault").is_disabled()
            q("#routerFail").click()
            assert host.get_attribute("data-mode") == "fault" and q("#routerHalt").is_visible()
            q("#routerNormal").click()
            assert q('[data-port="O0"] .rtData b').inner_text() == "A001"
            assert q('[data-port="I1"] .rtAction').inner_text() == "等待"
            assert q("#routerNext").is_enabled()
            pg.reload()
            q('#routerLab[data-state=ready][data-tick="1"][data-predict="open"]').wait_for()
            q("#sourceCode .codebody").first.wait_for()
            assert q('a[href="#/debug/router2"]').count() >= 1
            for lesson in lessons:
                path = "lesson/" + lesson["id"]
                q(f'.related a[href="#/{path}"]').first.click()
                wait_page(path)
                assert q("#main h1").first.inner_text() == lesson["title"]
                q("#routerDiff").click()
                assert host.get_attribute("data-tick") == "3"
                q("#routerNext").click()
                assert q("#routerHalt").is_visible() and q("#routerNext").is_disabled()
                q("#routerLog summary").click()
                verify_rows(4, True, [3, 1])
                fit()
                answer = lesson["quiz"]["answer"]
                q(f'#quiz [data-action="answer:{answer}"]').click()
                q('#quiz .feedback.right a[href="#/project/router2"]').click()
                wait_page("project/router2")
            q('a[href="#/debug/router2"]').first.click()
            q('#main[data-route="debug/router2"] .evidence').wait_for()
            assert host.count() == 0
            assert q(".evidence code").all_text_contents() == case["lines"]
            q('[data-action="evidence:3"]').click()
            q("#finding .bad").wait_for()
            q('[data-action="evidence:2"]').click()
            q("#finding .right").wait_for()
            q('[data-action="debugLog"]').click()
            q("#dialog .log").wait_for()
            assert q("#dialog .log").text_content().strip() == fault.strip()
            pg.keyboard.press("Escape")
            q('#finding a[href="#/project/router2"]').click()
            wait_page("project/router2")
            print(w, "PASS project, both lessons, debug, all port states, counts and line numbers")

        assert {normal_url, fault_url, base + "/router2.js", base + "/router2.css"} <= observed
        # Delay a response across a real hash navigation and deliver an invalid stale response.
        stalled = []
        pg.route(fault_url, lambda r: stalled.append(r), times=1)
        with pg.expect_request(fault_url):
            pg.goto(base + "/#/lesson/router-slots")
        q('#main[data-route="lesson/router-slots"] #routerLab[data-state=loading]').wait_for()
        visit("lesson/router-hold")
        [old] = stalled
        old.fulfill(json={"text": "stale"})
        pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        wait_page("lesson/router-hold")
        overrides.update({normal_url: good.replace("\n", "\r\n"), fault_url: fault.rstrip("\n")})
        visit()
        q("#routerFail").click()
        verify_rows(4, True, [3, 1])
        invalid = [(fault, good), (good, good), (fault, fault), ("", fault), (good, "")]
        for a, b in [
            ("TRACE tick=1 ", "TRACE tick=2 "), ("TRACE tick=11 ", "TRACE tick=12 "),
            ("rst=1", "rst=0"), ("iv=11", "iv=01"), ("ir=01", "ir=00"), ("dest=01", "dest=10"),
            ("i0=a002", "i0=a001"), ("i1=b001", "i1=0000"), ("ov=11", "ov=00"),
            ("or=10", "or=01"), ("src=10", "src=00"), ("o0=a001", "o0=a002"), ("o1=a002", "o1=0000"),
            ("take=11", "take=01"), ("send=11", "send=10"), ("accepted=8 delivered=8", "accepted=7 delivered=8"),
            ("TRACE tick=7 ", "TRACE tick=6 \nTRACE tick=7 ")
        ]:
            before, command, timeline = good.partition("$ ./obj_dir/Vtimeline")
            invalid.append((before + command + timeline.replace(a, b, 1), fault))
        for a, b in [
            ("iv=01 ir=01", "iv=11 ir=01"), ("ir=10", "ir=00"),
            ("src=01 o0=b001", "src=00 o0=a001"), ("take=10", "take=00"), ("o0=b001", "o0=0000"),
            ("tick=4 out=0", "tick=3 out=0"), ("HOLD_BROKEN", "OTHER"),
            ("expected=a001 got=b001", "expected=a001 got=a001"),
            ("[51] %Fatal", "[51] %Fatal: timeline.sv:41\n[51] %Fatal"), ("Aborting...", ""),
            ("timeline.sv:41", "timeline.sv:42")
        ]:
            before, command, timeline = fault.partition("$ ./obj_dir/Vtimeline")
            invalid.append((good, before + command + timeline.replace(a, b, 1)))
        invalid += [(good.replace("PASS router2 |", "FAIL router2 |"), fault),
                    (good, fault.replace("DETECTED router2", "PASS router2")),
                    (good.replace("$ ./obj_dir/Vtimeline", "$ ./obj_dir/Vother"), fault),
                    (good, fault.replace("EXIT -6", "EXIT 0")),
                    (good, fault.replace("$ ./obj_dir/Vtimeline", "")),
                    (good, fault.replace("cd387daa", "deadbeef")),
                    (good.replace(" --assert -j 4 --top-module timeline", " --no-assert -j 4 --top-module timeline"), fault),
                    (good, fault.replace("Scratch only: free_out", "Unmodified: free_out")),
                    (good, fault.replace("EXIT 0\n\n$ ./obj_dir/Vtimeline", "EXIT 1\n\n$ ./obj_dir/Vtimeline"))]
        for i, pair in enumerate(invalid):
            assert pair != (good, fault), i
            overrides.update({normal_url: pair[0], fault_url: pair[1]})
            try:
                visit("lesson/router-hold" if i % 2 else "lesson/router-slots", "error")
            except Exception as ex:
                raise AssertionError(f"malformed log pair {i} did not fail closed") from ex
            assert q("#routerScene").count() == 0 and q("#routerLab [role=alert]").is_visible()
        print("Malformed, swapped or missing log pairs rejected:", len(invalid))
        overrides.clear()
        visit()
        q("#routerFail").click()
        verify_rows(4, True, [3, 1])
        assert not errors, errors
        browser.close()


def main():
    with tempfile.TemporaryDirectory(prefix="ic-router-ui-") as tmp:
        with server.make_server(0, Path(tmp)) as httpd:
            httpd.RequestHandlerClass = ReadOnly
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                run_browser(f"http://127.0.0.1:{httpd.server_port}")
            finally:
                httpd.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
