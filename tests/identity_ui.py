"""Exercise the async FIFO evidence panel on the project and week five. No simulation.

Run python tests/identity_ui.py [--shots DIR] [--port PORT]. Uses fresh Chrome profiles.
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT=next(p for p in Path(__file__).resolve().parents if (p/"server.py").is_file())
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True
RUNS={
    "fifo_full_test": (232,237,243,259,273,275,276,308,87,413,3),
    "fifo_empty_test": (353,358,364,380,394,396,397,429,500,0,2914),
    "fifo_random_test": (111,116,122,138,152,154,155,187,297,203,5)
}


@contextmanager
def site(port):
    if port is not None:
        yield f"http://127.0.0.1:{port}/"
        return
    import server

    class Reader(server.App):
        def do_POST(self):
            return self.reject_post(405)
        def log_message(self,*args):
            pass

    with tempfile.TemporaryDirectory(prefix="ic-identity-") as folder, server.make_server(0,Path(folder)) as service:
        service.RequestHandlerClass=Reader
        worker=threading.Thread(target=service.serve_forever,daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}/"
            assert not service.batches.history()
        finally:
            service.shutdown()
            worker.join(5)


class Visit:
    def __init__(self, browser, base, width, shots, errors, damage=None):
        self.base, self.width, self.shots = base,width,shots
        self.damage, self.changed = damage,False
        touch=width<600
        self.ctx=browser.new_context(viewport={"width":width,"height":650 if width!=390 else 790},
            has_touch=touch,is_mobile=touch,locale="zh-CN",timezone_id="Asia/Shanghai")
        self.page=self.ctx.new_page()
        self.page.set_default_timeout(7000)
        self.page.on("pageerror",lambda e:errors.append(f"{width} page error {e}"))
        self.q=self.page.locator
        def guard(route):
            req=route.request
            if req.method!="GET" or not req.url.startswith(self.base):
                errors.append(req.method+" "+req.url)
                return route.abort()
            if damage and req.url==base+"api/text/"+damage[0]:
                result=route.fetch()
                data=result.json()
                altered=damage[1](data["text"])
                assert altered!=data["text"]
                data["text"]=altered
                self.changed=True
                return route.fulfill(response=result,json=data)
            route.continue_()
        self.page.route("**/*",guard)

    def visit(self, route):
        self.page.goto(self.base+"#/"+route)
        self.q(f'#main[data-route="{route}"]').wait_for()
        state="error" if self.damage else "ready"
        self.q(f'#identityLab[data-state="{state}"]').wait_for()
        if self.damage:
            assert self.changed
            expect(self.q("#identityLab [role=alert]")).to_be_visible()
            assert not self.q("#identityLab :is(button,select,details)").count()
        else:
            expect(self.q("#idPick")).to_have_value("fifo_full_test")
        self.fit()

    def fit(self):
        assert self.page.evaluate("""()=>{
          const lab=document.querySelector('#identityLab')
          return document.documentElement.scrollWidth<=innerWidth+1 && lab.scrollWidth<=lab.clientWidth+1 &&
            [...lab.querySelectorAll('select,code,button')].every(e=>!e.clientWidth||e.scrollWidth<=e.clientWidth+1)
        }"""), (self.width,self.page.url)

    def tap(self,css):
        x=self.q(css)
        (x.tap if self.width<600 else x.click)()

    def shot(self, tag, css):
        if not self.shots:
            return
        self.shots.mkdir(exist_ok=True,parents=True)
        self.q(css).evaluate("el=>el.scrollIntoView({block:'center'})")
        self.page.screenshot(path=self.shots/f"{self.width}-{tag}.png",animations="disabled")

    def inspect(self, route):
        self.visit(route)
        label=route.split('/')[0]
        week=route.startswith("weeks")
        work=self.q("#work").input_value() if week else ""
        self.shot(label+"-start","#idWho")
        for test,values in RUNS.items():
            start,top,read_mon,write_mon,rd,sb,wr,end,accepted,blocked,ignored=values
            self.q("#idPick").select_option(test)
            expect(self.q("#identityLab")).to_have_attribute("data-test",test)
            assert self.q("#idWho code").all_text_contents()==[test,"uvm_test_top","fifo_random_test","fifo_base_test"]
            assert self.q("#idResult .idCount b").all_text_contents()==["500",str(accepted),str(blocked)]
            result=self.q("#idResult").inner_text()
            clock="17 ns，读时钟周期 10 ns" if test=="fifo_empty_test" else "10 ns，读时钟周期 17 ns"
            assert all(x in result for x in [clock,"XSim 2023.2","UVM 1.2","种子 1",f"{ignored} 次空读","失配 0"])
            self.fit()
            self.tap(f'#idWho [data-id-show="0-{start}"]')
            expect(self.q("#idPeek")).to_contain_text(f"Running test {test}")
            self.tap("#idTree summary")
            for side,t in (("w",write_mon),("r",read_mon)):
                expect(self.q("#idTree")).to_contain_text(f"uvm_test_top.env.{side}agt.mon")
                expect(self.q("#idTree")).to_contain_text(f"L{t}")
            self.tap("#idRaw summary")
            evidence=self.q("#idRaw").inner_text()
            for item in RUNS:
                assert (item in evidence)==(item==test)
            assert "tb_fifo_directed" not in evidence
            for no,text in ((start,f"Running test {test}"),(top,"uvm_test_top"),(rd,f"ignored(empty)={ignored}"),
                            (wr,f"dropped(full)={blocked}"),(sb,f"matches={accepted} mismatches=0"),(end,"PASS "+test)):
                expect(self.q(f'#idRaw [data-id-line="{no}"]')).to_contain_text(text)
            self.tap("#idSource summary")
            source=self.q("#idSource").inner_text()
            assert f"class {test} extends fifo_base_test" in source
            assert 'run_test("fifo_random_test")' in source
            assert all(s in source for s in ('print_topology()', 'wagt.mon.ap.connect(sb.wr_imp)', 'ragt.mon.ap.connect(sb.rd_imp)'))
            self.tap("#idReadback summary")
            for choice,hint in (("uvm_test_top","实例名"),("fifo_base_test","基类"),(test,"正确")):
                self.tap(f'[data-id-answer="{choice}"]')
                expect(self.q("#idFeedback")).to_contain_text(hint)
            if test=="fifo_full_test":
                for tag,css in (("result","#idResult"),("tree","#idTree"),("raw",'#idRaw [data-id-line="232"]'),("question","#idReadback")):
                    self.shot(label+"-"+tag,css)
            self.fit()
        self.q("#idPick").select_option("fifo_full_test")
        assert not self.q("#idPeek").count()
        assert not self.q("#idFeedback").inner_text()
        self.page.reload()
        self.q('#identityLab[data-state=ready][data-test="fifo_full_test"]').wait_for()
        if week:
            assert self.q("#work").input_value()==work
        assert self.page.evaluate("""()=>{
          const s=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
          return !Object.keys(s.ran||{}).length && !Object.keys(s.predict||{}).length && !s.done?.['uvm-async']
        }""")
        print(f"PASS {self.width}px {route}: 3 launches, source, topology, counts, reset and progress isolation",flush=True)


def run(base,shots):
    with urlopen(base+"api/library",timeout=20) as req:
        project=next(x for x in json.load(req)["projects"] if x["id"]=="uvm-async")
    files={x["path"]:x["key"] for x in project["files"]}
    log=project["logKey"]
    invalid=[
       ("truncated",log,lambda s:s.rsplit("PASS ALL",1)[0]),
       ("mixed",log,lambda s:s.replace("Running test fifo_full_test","Running test fifo_random_test")),
       ("monitor",log,lambda s:s.replace("dropped(full)=413","dropped(full)=412")),
       ("default",files["async/tb/uvm/tb_top.sv"],lambda s:s.replace("fifo_random_test","fifo_full_test")),
       ("base",files["async/tb/uvm/fifo_tests.svh"],lambda s:s.replace("extends fifo_base_test","extends uvm_test")),
       ("crossed",files["async/tb/uvm/fifo_env.svh"],lambda s:s.replace("sb.rd_imp","sb.wr_imp"))]
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in (320,390,1440):
            visit=Visit(browser,base,width,shots,errors)
            try:
                for route in ("project/uvm-async","weeks/5"):
                    visit.inspect(route)
            finally:
                visit.ctx.close()
        for i,(name,key,damage) in enumerate(invalid):
            visit=Visit(browser,base,320,shots,errors,(key,damage))
            try:
                visit.visit("weeks/5" if i%2 else "project/uvm-async")
                if not i:
                    visit.shot("invalid","#identityLab")
                print("PASS rejected",name,flush=True)
            finally:
                visit.ctx.close()
        browser.close()
    assert not errors,errors
    print("PASS FIFO identity without simulations")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots",type=Path)
    parser.add_argument("--port",type=int)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
