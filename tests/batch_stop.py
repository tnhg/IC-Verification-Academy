"""Live two-tab interruption test on an isolated history directory."""
from pathlib import Path
import tempfile
import threading
import sys
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server

with tempfile.TemporaryDirectory() as local, sync_playwright() as p:
    srv=server.make_server(0,local)
    base=f'http://127.0.0.1:{srv.server_port}/#/runs'
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    browser=p.chromium.launch(channel='chrome')
    a=browser.new_page(viewport={'width':1280,'height':900})
    b=browser.new_page(viewport={'width':360,'height':786})
    try:
        a.goto(base)
        a.locator('[data-action="batchPreset:clear"]').click()
        for job in ('uvm-bridge','uvm-bridge!'):
            a.locator(f'[data-job="{job}"]').check()
        a.locator('[data-action="batchStart:regression"]').click()
        a.locator('.reportRow .b-running').first.wait_for(timeout=5000)
        b.goto(base)
        b.locator('.busyLink').wait_for(timeout=4000)
        assert b.locator('[data-action="batchStart:regression"]').is_disabled()
        b.locator('[data-job="ram"]').check()
        assert b.locator('[data-action="batchStart:regression"]').is_disabled()
        b.goto(base+'/closure')
        b.locator('.busyLink').wait_for(timeout=4000)
        b.locator('[data-cover="close-r0"]').check()
        assert b.locator('[data-action="batchStart:closure"]').is_disabled()
        print('PASS second tab disables both builders even after changing selection',flush=True)
        a.bring_to_front()
        a.locator('[data-action="batchStop"]').click()
        a.locator('.b-stopping').wait_for(timeout=6000)
        receipt=a.url
        project=base.removesuffix('runs')+'project/uvm-bridge'
        a.goto(project)
        a.locator('#note').fill('检查写错误响应')
        assert a.locator('#gate .pass').count()==0
        a.locator('#gate .pass').wait_for(timeout=180000)
        assert '本机重跑成功' in a.locator('#gate .pass').inner_text()
        assert '通关条件' in a.locator('#gate').inner_text()
        assert a.locator('#note').input_value()=='检查写错误响应'
        b.goto(project)
        b.locator('#gate').wait_for()
        assert b.locator('#gate .pass').count()==0
        print('PASS auto credit after leaving report, note retained, no credit to other profile',flush=True)
        a.goto(receipt)
        a.locator('.b-stopped').wait_for(timeout=180000)
        assert a.locator('.reportRow .b-passed').count()==1
        assert a.locator('.reportRow .b-skipped').count()==1
        assert len(srv.batches.history())==1
        print('PASS actual UVM bridge completed, pending mutation skipped, one report only',flush=True)
        a.locator('[data-action="batchRetry"]').click()
        a.locator('#main[data-route="runs"] .runRows').wait_for(timeout=5000)
        checked=a.locator('[data-job]:checked')
        actual=checked.evaluate_all("xs=>xs.map(x=>x.dataset.job)")
        assert actual==['uvm-bridge!'], actual
        print('PASS reselect only unfinished tasks without automatic submission')
    finally:
        browser.close()
        with server.LOCK:
            srv.shutdown()
            srv.server_close()
