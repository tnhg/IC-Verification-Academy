"""Verify handle examples, evidence, answer feedback and sampling-point return links."""
from pathlib import Path
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
import server


def check(page,base,width):
    url=base+'/#/lesson/sv-handle-pass'
    page.set_default_timeout(18000)
    page.goto(url)
    q=page.locator
    if width==390:
        page.get_by_role('button',name='深色模式').click()
    for i,name in enumerate(['handle-input','handle-inout']):
        q('#handlePass[data-state=ready]').wait_for()
        q(f'[data-hp-group="{i}"]').click()
        expect(q('#hpVerdict')).to_contain_text('一致')
        q('[data-hp-at="0"]').click()
        expect(q('#hpVerdict')).to_contain_text('差异')
        q('#handlePass summary').click()
        expected=(['REF local=17 caller=9 old=9','REF local=17 caller=17 old=9'] if not i
                  else ['DURING a=8 b=8','DURING a=8 b=12'])
        for row in expected:
            assert row in q('#hpRaw').inner_text()
        for f in range(3):
            q(f'[data-hp-file="{f}"]').click()
            path=(ROOT/('labs/exercises/src/'+name+'.sv') if not f else
                  ROOT/('labs/exercises/logs' if f==1 else 'research/round24/handles')/(name+'.log'))
            assert q('dialog[open] .hpFile').text_content()==path.read_text('utf8')
            page.keyboard.press('Escape')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        q('#hpLink a').click()
        q('#predictCode div').first.wait_for()
        q('[data-action="predict:1"]').click()
        q('#hpFeedback[data-state=ready]').wait_for()
        output=q('#hpFeedback').inner_text()
        assert 'RESULT' in output and all(row in output for row in expected)
        if i:
            assert '语义预期' in output
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        q(f'[data-action="predict:{i*2}"]').click()
        q('#hpFeedback[data-state=ready]').wait_for()
        expect(q('#prediction .feedback')).to_have_class('feedback right')
        q('#hpFeedback a').click()
        q(f'#handlePass[data-state=ready][data-group="{i}"][data-at="0"]').wait_for()
        expect(q('#hpRows')).to_be_in_viewport()
    print('PASS',width,'both original sources, four logs, mid-task rows and both quiz returns')


def main():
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
                for width in (320,390,1440):
                    page=browser.new_page(viewport={'width':width,'height':720 if width>320 else 640},
                                          is_mobile=width<500,has_touch=width<500)
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    check(page,base,width)
                    page.close()
                page=browser.new_page()
                db,_=server.library()
                for ref in db['handlePass'].values():
                    target=base+'/api/text/'+ref['key']
                    page.route(target,lambda r:r.fulfill(json={'text':'truncated'}))
                    page.goto(base+'/#/lesson/sv-handle-pass')
                    page.locator('#handlePass[data-state=error] [role=alert]').wait_for(timeout=12000)
                    assert not page.locator('#hpRows').count()
                    page.unroute(target)
                browser.close()
                assert not errors,errors
                print('PASS six altered sources or logs hidden, no POST')
        finally:
            srv.shutdown()


if __name__=='__main__':
    main()
