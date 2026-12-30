"""Verify the existing generic UI without invoking a simulator or touching user state."""
from pathlib import Path
import sys, tempfile, threading
from playwright.sync_api import sync_playwright,expect
BASE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(BASE.parent))
import server

errors=[]
class ReadOnly(server.App):
    def do_POST(self):
        errors.append("POST "+self.path)
        self.reply({"error":"read only"},405)
    def log_message(self,*args):
        pass

with tempfile.TemporaryDirectory(dir=BASE) as td, server.make_server(0,Path(td)) as srv:
    srv.RequestHandlerClass=ReadOnly
    url=f"http://127.0.0.1:{srv.server_port}/#/"
    t=threading.Thread(target=srv.serve_forever,daemon=True)
    t.start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel="chrome")
            for width in (320,390,1440):
                page=browser.new_page(viewport={"width":width,"height":900})
                page.set_default_timeout(18000)
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("response",lambda r:print("HTTP",r.status,r.url,flush=True) if r.status>=400 else None)
                q=page.locator
                page.goto(url+"lesson/uvm-analysis-alias")
                try:
                    q("#sourceCode .codebody").first.wait_for()
                except Exception:
                    print(page.url,errors,page.locator("body").inner_text()[:400],flush=True)
                    raise
                assert len(q("#sourceCode .lit").all_text_contents())==32
                assert any("must not modify" in s for s in q("#sourceCode .lit").all_text_contents())
                expect(q('a[href="#/lesson/sv-handle-pass"]').first).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                q('a[href="#/practice/broadcast-alias"]').first.click()
                q("#predictCode div").first.wait_for()
                assert "function void write(input packet t);" in q("#predictCode").text_content()
                q('[data-action="predict:0"]').click()
                expect(q("#prediction .bad")).to_be_visible()
                q('[data-action="predict:1"]').click()
                expect(q("#prediction .right")).to_be_visible()
                msg=q("#prediction .right").text_content()
                assert "changed=2 first=1" in msg and "changed=0 first=0" in msg
                for action,name in (("svLog","normal"),("svFaultLog","fault")):
                    q(f'[data-action="{action}:broadcast-alias"]').click()
                    q("#dialog .log").wait_for()
                    assert q("#dialog .log").text_content()==(BASE.parent/f"labs/broadcast/logs/{name}.log").read_text("utf8")
                    page.keyboard.press("Escape")
                    expect(q("#dialog")).not_to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                print("PASS",width,"broadcast source anchor, prerequisite, prediction and both exact logs",flush=True)
                page.close()
            browser.close()
            assert not errors and not srv.batches.history(),errors
    finally:
        srv.shutdown()
        t.join(5)
