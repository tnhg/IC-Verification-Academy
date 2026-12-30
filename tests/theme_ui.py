"""Hold one read-only course response. The saved theme must survive the wait and both reloads."""
from pathlib import Path
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

def run(page,base):
    page.set_default_timeout(20000)
    page.goto(base+'/#/practice/report-catcher')
    q=page.locator
    q('#reportLab[data-state=ready]').wait_for()
    dark=lambda: page.evaluate("document.documentElement.classList.contains('dark')")
    saved=lambda: page.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1')).dark")
    assert not dark()
    for expected in (True,False):
        q('button[data-action=theme]').click()
        assert saved()==dark()==expected
        pending=[]
        page.route('**/api/library',lambda route: pending.append(route))
        page.reload(wait_until='commit')
        q('#main').wait_for(state='attached')
        for _ in range(200):
            if pending:
                break
            page.wait_for_timeout(35)
        assert len(pending)==1
        before=dark()
        print('Theme',expected,'saved',saved(),'while waiting for catalog',before,flush=True)
        assert saved()==expected
        pending[0].continue_()
        q('#reportLab[data-state=ready]').wait_for()
        assert dark()==saved()==expected
        page.unroute('**/api/library')
        if '--observe' not in sys.argv:
            assert before==expected
    print('PASS click, storage, in-flight catalog and full reload' if '--observe' not in sys.argv else 'Baseline measured')


if __name__=='__main__':
    errors=[]
    class ReadOnly(server.App):
        def do_POST(self):
            errors.append(self.path)
            self.reply({'error':'read only'},405)
        def log_message(self,*args):
            pass
    with tempfile.TemporaryDirectory() as td,server.make_server(0,Path(td)) as srv:
        srv.RequestHandlerClass=ReadOnly
        base=f'http://127.0.0.1:{srv.server_port}'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(channel='chrome')
                page=browser.new_page(viewport={'width':1320,'height':850})
                page.on('pageerror',lambda e:errors.append(str(e)))
                run(page,base)
                browser.close()
            assert not errors,errors
        finally:
            srv.shutdown()
