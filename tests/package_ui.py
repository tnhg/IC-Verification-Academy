"""Smoke-test the locally built distribution, isolated from the development server."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from playwright.sync_api import sync_playwright
import sys,threading
OUT=Path(__file__).resolve().parents[1]/'output'
with TemporaryDirectory(dir=OUT) as tmp:
    with ZipFile(OUT/'芯验学堂-本地版.zip') as z:z.extractall(tmp)
    src=Path(tmp)/'IC-Academy'
    assert not (src/'labs/reporting').exists() or (src/'labs/reporting/cases.json').exists()
    sys.path.insert(0,str(src.resolve()))
    import server
    assert Path(server.__file__).resolve()==(src/'server.py').resolve()
    s=server.make_server(0,src/'.runs')
    threading.Thread(target=s.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as p:
            b=p.chromium.launch(channel='chrome')
            a=b.new_page(viewport={'width':390,'height':844})
            errs=[]
            a.on('pageerror',lambda err:errs.append(str(err)))
            library=a.request.get(f'http://127.0.0.1:{s.server_port}/api/library').json()
            faults={f['project']:f for f in library['faults']}
            projects={x['id']:x for x in library['projects']}
            samples={'no-entry':(3,3),'keep-word':(3,4),'flush-run':(256,257),'idle-count':(256,257)}
            # Last CHECK row for the starter and reference archives, respectively.
            bins={
                'bin-gate':('8 key=3 take=1 pct=100.000000','8 key=3 take=1 pct=50.000000'),
                'bin-space':('24 key=3 take=0 pct=100.000000','24 key=3 take=0 pct=100.000000'),
                'bin-twice':('24 key=3 take=0 pct=100.000000','24 key=4 take=1 pct=100.000000'),
                'bin-waits':('34 key=1 take=1 pct=66.666667','38 key=11 take=1 pct=100.000000'),
            }
            tlm={'peek':('A5','A5'),'snapshot':('3C','3C'),'full':('A5',)}
            # Independently computed ctrl, left, right values for both recorded runs.
            factory={
                'fac-type':((2,9,9),(2,2,9)),
                'fac-path':((9,18,9),(9,9,9)),
                'fac-order':((9,18,5),(9,5,5)),
            }
            # Normal finish time, early finish time, number of requests.
            drain={'path':(12,4,1),'overlap':(16,12,2),'rearm':(18,12,2)}
            # First accepted write: hardware, bad mirror, reports and a low-byte-only trial.
            byte_cases={'mask':('c33c','a65a',1,'A65A'),'field':('a652','d452',1,'A652'),
                        'repeat':('b542','a642',2,'A642')}
            assert {x['id'] for x in library['exercises'] if x['runner']=='bytelab'}=={'byt-'+s for s in byte_cases}
            # First lock difference, actors selected at 20 ns, fault read value.
            lock_cases={'pair':(17,'A 读','B 写','3C'),'child':(17,'C 读','—','A5'),
                        'grab':(12,'C 读','B 写','3C')}
            assert {x['id'] for x in library['exercises'] if x['runner']=='locklab'}=={'lck-'+s for s in lock_cases}
            # Observed wire, first mismatch and fault decode.
            pack_cases={'order':('669',2,3,'96'),'align':('0010',13,0,'01'),'swap':('2a7',0,7,'54')}
            assert {x['id'] for x in library['exercises'] if x['runner']=='packlab'}=={'pck-'+s for s in pack_cases}
            triage={f"runs/triage/{c['id']}":c for c in library['triage']['cases']}
            decisions={'gate-build':(5,6,'build'),'count-a':(47,2,'pass'),'count-b':(43,4,'issue'),
                       'count-c':(45,2,'merge'),'count-d':(43,1,'issue'),'count-e':(47,5,'hold'),
                       'spi-mode':(41,0,'detect')}
            assert {c['id'] for c in triage.values()}==set(decisions)
            assert {p['id']:len(p['points']) for p in library['plans']}=={'spi-plan':2,'uart-plan':2,'fifo-plan':3}
            plan_steps={f"plans/{plan['id']}/{step}":step for plan in library['plans']
                        for step in range(1,len(plan['points'])+2)}
            assert len(library['core'])==12 and all(len(u['days'])==5 for u in library['core'])
            core_days={f'core/{u+1}/{d+1}':(u,d,day)
                       for u,unit in enumerate(library['core']) for d,day in enumerate(unit['days'])}
            assert len(library['study'])==len(library['weeks'])==12
            assert {'edge','binary','reset','sva','uvm-factory','job-ticket'}<=library['revisit'].keys()
            for week in library['weeks']:
                assert len(library['revisit'].keys() & set(week['lessons']))>=2,week['title']
            paths=[
                ('runs/history','.empty'),
                ('core','.coCatalog .coItem'),
                *[(route,f'#coToday[data-co="{u}.{d}"]') for route,(u,d,_) in core_days.items()],
                ('plans','#planShelf'),
                *[(route,f'#planBench[data-index="{step}"][data-state=ready]') for route,step in plan_steps.items()],
                ('study','#studyStart'),
                ('study/review','#studyReview'),
                ('study/outline','#studyOutline'),
                ('lesson/edge','#quiz'),
                ('first','#firstLab[data-state=ready]'),
                ('lesson/sv-typed-slot','#quiz'),
                ('practice/typed-slot','#predictCode div'),
                ('lesson/uvm-config-route','#sourceCode .codebody'),
                ('practice/cfg-route','#configLab[data-state=ready]'),
                ('practice/cfg-type','#configLab[data-state=ready]'),
                ('practice/cfg-handle','#configLab[data-state=ready]'),
                ('practice/cfg-refresh','#configLab[data-state=ready]'),
                ('lesson/job-config-review','#quiz'),
                ('project/router2','#routerLab[data-state=ready]'),
                ('project/rle','#rleLab[data-state=ready]'),
                ('debug/rle','#finding'),
                ('lesson/rle-count','#rleLab[data-state=ready]'),
                ('lesson/rle-last','#rleLab[data-state=ready]'),
                ('lesson/router-hold','#routerLab[data-state=ready]'),
                ('lesson/sv-range','#quiz'),
                ('constraints/addr-set','#csReport[data-mode=preview]'),
                ('constraints/byte-range','#csReport[data-mode=preview]'),
                ('constraints/timer-mask','#csReport[data-mode=preview]'),
                ('constraints/fifo-legal','#csReport[data-mode=preview]'),
                ('lesson/uvm-rnd-guard','#sourceCode .codebody'),
                ('practice/rnd-guard','#randomLab[data-state=ready]'),
                ('practice/rnd-macro','#randomLab[data-state=ready]'),
                ('practice/rnd-hook','#randomLab[data-state=ready]'),
                ('lesson/job-random-review','#quiz'),
                ('project/apbtimer','#timerLab[data-state=ready]'),
                ('debug/apbtimer','#finding'),
                ('runs/signoff','#signoff[data-state=ready]'),
                ('project/nmea','#holdLab[data-state=ready]'),
                ('project/ttt','#tttLab[data-state=ready]'),
                ('lesson/job-verdict','#quiz'),
                ('practice/line-mask','#predictCode div'),
                ('practice/point-weight','#predictCode div'),
                ('lesson/uvm-finish-status','#sourceCode .codebody'),
                ('lesson/job-seed-evidence','#seedPanel'),
                *[('scorecode/'+t['id'],'#scoreLab[data-state=ready]') for t in library['scorecode']],
                ('practice/due-cycle','#predictCode div'),
                ('practice/opposite-ends','#predictCode div'),
                ('lesson/sv-queue-ends','#quiz'),('lesson/sv-due-cycle','#quiz'),
                ('lesson/score-contract','#quiz'),('lesson/job-score-review','#quiz'),
                ('methods/write-copy','#methodLab[data-state=ready]'),
                ('project/traffic','#trafficLab[data-state=ready]'),
                ('project/axiswide','#axisLab[data-state=ready]'),
                ('practice/object-snapshot','#predictCode div'),
                ('lesson/uvm-object-compare','#sourceCode .codebody'),
                ('stimulus/drive-pattern','#driveLab[data-state=ready]'),
                ('practice/seq-done','#sequenceLab[data-state=ready]'),
                ('project/axigpio','#gpioLab[data-state=ready]'),
                ('project/seqdet','#sourceCode .codebody'),
                ('lesson/uvm-seq-seed','#sourceCode .codebody'),
                ('lesson/stim-vectors','#quiz'),
                ('workshop/fire','#expr'),
                ('project/rr','#rrView .rrCompare'),
                ('lesson/div-steps','#dividerLab[data-state=ready]'),
                ('practice/report-catcher','#reportLab[data-state=ready]'),
                ('project/ram','#ramView button'),
                ('project/power','#powerLab[data-state=ready]'),
                ('lesson/power-count','#powerLab[data-state=ready]'),
                ('lesson/power-fault','#powerLab[data-state=ready]'),
                ('debug/power','#ticketLab[data-state=locked]'),
                ('lesson/uvm-event-slice','#sourceCode .codebody'),
                ('lesson/uvm-event-data','#sourceCode .codebody'),
                ('lesson/uvm-event-reset','#sourceCode .codebody'),
                ('practice/evt-slice','#eventLab[data-state=ready]'),
                ('practice/evt-data','#eventLab[data-state=ready]'),
                ('practice/evt-reset','#eventLab[data-state=ready]'),
                ('lesson/job-event-review','#quiz'),
                ('lesson/job-sva-review','#quiz'),
                *[('properties/'+name,'#prReport[data-mode=preview] #prSample') for name in samples],
                ('debug/router2','#ticketLab[data-state=locked]'),
                ('project/syncfifo','#syncfifoLab[data-state=ready]'),
                ('lesson/fifo-edge','#syncfifoLab[data-state=ready]'),
                ('lesson/fifo-wrap','#syncfifoLab[data-state=ready]'),
                ('debug/syncfifo','#ticketLab[data-state=locked]'),
                ('lesson/sv-funnel','#lineageLab[data-state=idle]:not([open]) > summary'),
                ('lesson/sv-implication','#lineageLab[data-state=idle]:not([open]) > summary'),
                *[('bins/'+name,'#binLab[data-state=ready] #bnReport[data-mode=preview] #bnSample') for name in bins],
                *[('lesson/uvm-tlm-'+name,'#sourceCode .codebody') for name in tlm],
                *[('practice/tlm-'+name,'#tlmLab[data-state=ready]') for name in tlm],
                ('lesson/job-tlm-review','#quiz'),
                ('project/uartvote','#uartvoteLab[data-state=ready]'),
                ('lesson/uart-bits','#uartvoteLab[data-state=ready]'),
                ('lesson/uart-noise','#uartvoteLab[data-state=ready]'),
                ('debug/uartvote','#ticketLab[data-state=locked]'),
                *[('lesson/uvm-'+name,'#sourceCode .codebody') for name in factory],
                *[('practice/'+name,'#factoryLab[data-state=ready]') for name in factory],
                ('lesson/job-fac-review','#quiz'),
                ('project/manchester','#manchesterLab[data-state=ready]'),
                ('lesson/manchester-pairs','#manchesterLab[data-state=ready]'),
                ('lesson/manchester-phase','#manchesterLab[data-state=ready]'),
                ('debug/manchester','#ticketLab[data-state=locked]'),
                *[('lesson/uvm-drain-'+name,'#sourceCode .codebody') for name in drain],
                *[('practice/drn-'+name,'#drainLab[data-state=ready]') for name in drain],
                ('lesson/job-drain-review','#quiz'),
                ('lesson/reset','.snippet .rdWord'),
                ('weeks/5','#identityLab[data-state=ready]'),
                ('project/uvm-async','#identityLab[data-state=ready]'),
                ('lesson/firstuvm-route','.asInvite'),
                ('lesson/firstuvm-clock','.asInvite'),
                *[(f'assemble/{j}',f'#assembly[data-state=ready][data-step="{j}"]') for j in range(1,5)],
                ('lesson/job-first-pixel','#bootStudy[data-state=ready]'),
                ('lesson/sv-pulse-window','#pulseWin[data-state=ready]'),
                ('practice/pulse-window','#predictCode div'),
                ('practice/pixel-enable','#predictCode div'),
                ('lesson/uvm-bash-flip','#bashScope[data-state=ready]'),
                ('lesson/uvm-bash-mask','#bashScope[data-state=ready]'),
                ('lesson/job-bash-review','#bashScope[data-state=ready]'),
                ('project/fir4','#fir4Lab[data-state=ready]'),
                ('lesson/fir4-window','#fir4Lab[data-state=ready]'),
                ('lesson/fir4-stall','#fir4Lab[data-state=ready]'),
                ('lesson/sv-fir-floor','#firFixedLab[data-state=ready]'),
                ('lesson/sv-fir-rails','#firFixedLab[data-state=ready]'),
                ('lesson/fir4-button','#firButtonLab[data-state=ready]'),
                ('lesson/job-fir-signoff','#firReview[data-state=ready]'),
                ('workshop/fire/core-1-5','#coBack'),
                ('debug/fir4','#ticketLab[data-state=locked]'),
                ('lesson/uvm-pred-hook','#predScope[data-state=ready]'),
                ('lesson/uvm-pred-check','#predScope[data-state=ready]'),
                ('lesson/job-pred-review','#predScope[data-state=ready]'),
                ('lesson/spi-echo','#spiByte[data-state=ready]'),
                ('project/spi-master/core-1-3/file-4','#sourceCode .codebody'),
                ('project/apbsram','#apbsramLab[data-state=ready]'),
                ('lesson/apbsram-counts','#apbsramLab[data-state=ready]'),
                ('lesson/apbsram-mutations','#apbsramLab[data-state=ready]'),
                ('debug/apbsram','#ticketLab[data-state=locked]'),
                ('lesson/sv-miso-release','#misoLab[data-state=ready]'),
                ('lesson/sv-miso-share','#misoLab[data-state=ready]'),
                ('practice/miso-release','#predictCode div'),
                ('practice/miso-share','#predictCode div'),
                ('lesson/job-ticket','a[href="#/debug/uvm-bridge"]'),
                ('debug/uvm-bridge','#ticketLab[data-state=locked]'),
                ('debug/uvm-alu','#ticketLab[data-state=locked]'),
                ('project/spislave','#spislaveLab[data-state=ready]'),
                ('lesson/spi-edge','#spislaveLab[data-state=ready]'),
                ('lesson/spi-commit','#spislaveLab[data-state=ready]'),
                ('debug/spislave','#ticketLab[data-state=locked]'),
                ('lesson/job-apbi2s-coverage','#branchCase[data-state=ready]'),
                ('project/nec','#necLab[data-state=ready]'),
                ('lesson/nec-envelope','#necLab[data-state=ready]'),
                ('lesson/nec-snapshot','#necLab[data-state=ready]'),
                ('debug/nec','#ticketLab[data-state=locked]'),
                ('project/apbi2s','#apbi2sLab[data-state=ready]'),
                ('lesson/apbi2s-stream','#apbi2sLab[data-state=ready]'),
                ('lesson/apbi2s-irq','#apbi2sLab[data-state=ready]'),
                ('debug/apbi2s','#ticketLab[data-state=locked]'),
                ('lesson/sv-time-label','#quiz'),
                ('practice/time-label','#predictCode div'),
                ('lesson/secded-scrub','#scrubLab[data-state=ready]'),
                ('lesson/sv-word-start','#wordScope[data-state=ready]'),
                ('lesson/sv-cast-order','#castOrder[data-state=ready]'),
                ('practice/serial-window','#predictCode div'),
                ('practice/shift-cast','#predictCode div'),
                ('project/secded','#secdedLab[data-state=ready]'),
                ('lesson/secded-map','#secdedLab[data-state=ready]'),
                ('lesson/secded-flags','#secdedLab[data-state=ready]'),
                ('debug/secded','#ticketLab[data-state=locked]'),
                ('lesson/job-field-migrate','#flagBridge[data-state=ready]'),
                ('lesson/objects','#objectMap'),
                ('lesson/sv-handle-pass','#handlePass[data-state=ready]'),
                ('lesson/uvm-analysis-alias','#sourceCode .codebody'),
                *[('practice/'+n,'#predictCode div') for n in ['handle-input','handle-inout','broadcast-alias']],
                ('project/vga','#vgaLab[data-state=ready]'),
                ('lesson/vga-raster','#vgaLab[data-state=ready]'),
                ('lesson/vga-tear','#vgaLab[data-state=ready]'),
                ('debug/vga','#ticketLab[data-state=locked]'),
                ('project/banks','#banksLab[data-state=ready]'),
                ('lesson/banks-contend','#banksLab[data-state=ready]'),
                ('lesson/banks-response','#banksLab[data-state=ready]'),
                ('debug/banks','#ticketLab[data-state=locked]'),
                ('project/memuvm','#memuvmLab[data-state=ready]'),
                ('lesson/memuvm-path','#memuvmLab[data-state=ready]'),
                ('lesson/memuvm-reset','#memuvmLab[data-state=ready]'),
                ('debug/memuvm','#ticketLab[data-state=locked]'),
                ('project/mesi','#mesiLab[data-state=ready]'),
                ('lesson/mesi-state','#mesiLab[data-state=ready]'),
                ('lesson/mesi-proof','#mesiLab[data-state=ready]'),
                ('debug/mesi','#ticketLab[data-state=locked]'),
                ('lesson/job-bound','#witnessLab[data-state=ready]'),
                *[('lesson/sv-'+n,'#wvClass[data-state=ready]') for n in ['full-witness','env-filter','past-valid']],
                *[('practice/'+n,'#predictCode div') for n in ['full-witness','env-filter','past-valid']],
                ('project/cdcbus','#cdcbusLab[data-state=ready]'),
                ('lesson/cdc-sample','#cdcbusLab[data-state=ready]'),
                ('lesson/cdc-return','#cdcbusLab[data-state=ready]'),
                ('debug/cdcbus','#ticketLab[data-state=locked]'),
                ('lesson/job-cdc-tools','#cdcReview[data-state=ready]'),
                ('weeks/6','#weekBridge[data-state=ready]'),
                ('lesson/uvm-factory','#factoryDesk[data-state=ready]'),
                *[('lesson/uvm-vseq-'+n,'#sourceCode .codebody') for n in ['ready','join','stop']],
                *[('practice/vsq-'+n,'#vseqLab[data-state=ready]') for n in ['ready','join','stop']],
                ('lesson/job-vseq-review','#quiz'),
                ('lesson/job-alu-probe','#aluProbe[data-state=ready]'),
                ('lesson/job-field-review','#irqLab[data-state=ready]'),
                ('lesson/job-bank-study','#bankStudy[data-state=ready]'),
                ('lesson/sv-bank-map','#bankMap[data-state=ready]'),
                ('lesson/sv-time-precision','#quiz'),
                *[('practice/'+n,'#predictCode div') for n in ('bank-width','bank-stride','time-round')],
                *[('lesson/uvm-field-'+n,'#sourceCode .codebody') for n in ['compare','print','pack']],
                *[('practice/fld-'+n,'#fieldLab[data-state=ready]') for n in ['compare','print','pack']],
                ('lesson/job-bar-review','#quiz'),
                *[('lesson/uvm-bar-'+n,'#sourceCode .codebody') for n in ['count','reuse','reset']],
                *[('practice/bar-'+n,'#barrierLab[data-state=ready]') for n in ['count','reuse','reset']],
                ('project/credit','#creditLab[data-state=ready]'),
                ('lesson/credit-queue','#creditLab[data-state=ready]'),
                ('lesson/credit-return','#creditLab[data-state=ready]'),
                ('debug/credit','#ticketLab[data-state=locked]'),
                ('lesson/job-credit-selection','#creditPlan[data-state=ready]'),
                ('lesson/job-tap-review','#quiz'),
                *[('lesson/uvm-tap-'+n,'#sourceCode .codebody') for n in ['route','order','reset']],
                *[('practice/tap-'+n,'#tapLab[data-state=ready]') for n in ['route','order','reset']],
                ('project/apbscore','#apbscoreLab[data-state=ready]'),
                ('lesson/apb-scoreboard','#apbscoreLab[data-state=ready]'),
                ('lesson/apb-merge','#apbscoreLab[data-state=ready]'),
                ('lesson/sv-hit-union','#apbscoreLab[data-state=ready]'),
                ('lesson/sv-frame-tail','#quiz'),
                ('practice/frame-tail','#predictCode div'),
                ('practice/hit-union','#predictCode div'),
                ('debug/apbscore','#ticketLab[data-state=locked]'),
                ('project/vending','#vendingLab[data-state=ready]'),
                ('lesson/vending-sale','#vendingLab[data-state=ready]'),
                ('lesson/vending-buttons','#vendingLab[data-state=ready]'),
                ('lesson/sv-coin-cap','#vendingLab[data-state=ready]'),
                ('lesson/sv-bcd-read','#vendingLab[data-state=ready]'),
                ('practice/coin-cap','#predictCode div'),
                ('practice/bcd-read','#predictCode div'),
                ('debug/vending','#ticketLab[data-state=locked]'),
                ('project/cachewb','#cachewbLab[data-state=ready]'),
                ('lesson/cache-lines','#cachewbLab[data-state=ready]'),
                ('lesson/cache-victim','#cachewbLab[data-state=ready]'),
                ('debug/cachewb','#ticketLab[data-state=locked]'),
                *[('lesson/uvm-byte-'+name,'#sourceCode .codebody') for name in byte_cases],
                *[('practice/byt-'+name,'#byteLab[data-state=ready]') for name in byte_cases],
                ('lesson/job-byte-review','#quiz'),
                *[('lesson/uvm-lock-'+name,'#sourceCode .codebody') for name in lock_cases],
                *[('practice/lck-'+name,'#lockLab[data-state=ready]') for name in lock_cases],
                ('lesson/job-lock-review','#quiz'),
                *[('lesson/uvm-pack-'+name,'#sourceCode .codebody') for name in pack_cases],
                *[('practice/pck-'+name,'#packLab[data-state=ready]') for name in pack_cases],
                ('lesson/job-pack-review','#quiz'),
                ('runs/triage','#triage[data-state=ready]'),
                *[(path,f'#triage[data-state=ready][data-id="{t["id"]}"] #trCheck:enabled') for path,t in triage.items()],
                ('runs/closure','#coverageTotal')]
            for route,sel in paths:
                a.goto(f'http://127.0.0.1:{s.server_port}/#/{route}')
                parent='/'.join(route.split('/')[:2]) if route.startswith(('project/','workshop/')) else route.rsplit('/',1)[0] if route in core_days or route in plan_steps or route in triage else route
                a.locator(f'#main[data-route="{parent}"]').wait_for(timeout=5000)
                a.locator(sel).first.wait_for(timeout=5000,state='attached')
                if route=='plans':
                    assert a.locator('#planShelf .plGoals a').count()==len(plan_steps)
                if route in plan_steps:
                    plan=next(t for t in library['plans'] if t['id']==parent.split('/')[1])
                    assert a.locator('#planBench').get_attribute('data-key')==plan['id']
                    assert a.locator('#plSource option').count()==len(plan['sources'])
                    if plan_steps[route]>len(plan['points']):
                        first=plan['closure']['first']
                        a.locator('#plSource').select_option(first['source'])
                        row=a.locator(f'[data-pl-line="{first["line"]}"]')
                        row.click()
                        assert a.locator('#plSelected code').text_content()==row.locator('code').text_content()
                        assert 'L'+str(first['line']) in a.locator('#plSelected').inner_text()
                if route=='core':
                    assert a.locator('.coCatalog .coItem').count()==12
                if route in core_days:
                    u,d,day=core_days[route]
                    assert a.locator('#coToday h2').inner_text()==day['title']
                    if 'source' in day:
                        excerpt=day['source']
                        a.locator('#coSource[data-status=ready]').wait_for(timeout=5000)
                        assert projects[excerpt['project']]['commit']==excerpt['commit']
                        assert a.locator('#coSource .coLine').count()==excerpt['end']-excerpt['start']+1,route
                    else:
                        assert not a.locator('#coSource').count(),route
                    if route=='core/1/3':
                        a.locator('[data-core="pin:75"]').click()
                        assert 'L75' in a.locator('#coPins').inner_text()
                        a.locator('#coDraft').fill('归档核对 · 首笔 C1')
                    if route=='core/1/5':
                        assert a.locator('#coDraft').input_value()=='归档核对 · 首笔 C1'
                        assert 'L75' in a.locator('#coPins').inner_text()
                        assert '0xc1' in a.locator('[data-core="pin:33"]').inner_text().lower()
                if route=='first':
                    for name in ['ns','ew']:
                        a.locator(f'[data-fc="{name}"][data-value="100"]').click()
                    a.locator('[data-fc=next]').click()
                    a.locator('[data-fc=obs][data-value="7"]').click()
                    assert 'got=100/001' in a.locator('.fcLog').inner_text()
                if route=='project/rle':
                    a.locator('#rleDiff').click()
                    assert a.locator('#rleLab').get_attribute('data-tick')=='257'
                    assert a.locator('#rleLab').get_attribute('data-mode')=='fault'
                if route=='project/router2':
                    a.locator('#routerDiff').click()
                    a.locator('#routerFail').click()
                    assert 'A001' in a.locator('#routerLab').inner_text().upper()
                if route=='project/power':
                    a.locator('#powerDiff').click()
                    a.locator('#powerLab[data-mode=fault][data-tick="4"]').wait_for(timeout=5000)
                    a.locator('#powerFail').click()
                    a.locator('#powerLab[data-mode=fault][data-tick="5"]').wait_for(timeout=5000)
                    assert 'ACK_LOST' in a.locator('#powerExplain').inner_text()
                if route=='project/uartvote':
                    a.locator('#uartvoteDiff').click()
                    a.locator('#uartvoteLab[data-mode=fault][data-tick="4"]').wait_for(timeout=5000)
                    a.locator('#uartvoteFail').click()
                    a.locator('#uartvoteLab[data-mode=fault][data-tick="10"]').wait_for(timeout=5000)
                    assert 'WORD_MISMATCH' in a.locator('#uartvoteHalt').inner_text()
                if route=='project/manchester':
                    a.locator('#manchesterDiff').click()
                    a.locator('#manchesterLab[data-mode=fault][data-tick="2"]').wait_for(timeout=5000)
                    a.locator('#manchesterFail').click()
                    a.locator('#manchesterLab[data-mode=fault][data-tick="5"]').wait_for(timeout=5000)
                    assert 'VALID_MISMATCH tick=5 expected=0 actual=1 illegal_pair=1' in a.locator('#manchesterHalt').inner_text()
                    assert a.locator('#manchesterNext').is_disabled()
                    a.locator('#manchesterNormal').click()
                    a.locator('#manchesterNext').click()
                    a.locator('#manchesterLab[data-mode=normal][data-tick="6"]').wait_for(timeout=5000)
                if route=='lesson/reset':
                    a.locator('.snippet .rdWord').filter(has_text='q <= d').click()
                    a.locator('#rdDefinition #rdSaveWord').click()
                    assert '非阻塞赋值' in a.locator('#note').input_value()
                    a.locator('#rdDefinition .rdMore').click()
                    a.locator('#main[data-route="lesson/nba"] .rdReturn').click()
                    a.locator('#main[data-route="lesson/reset"] .snippet.rdFlash').wait_for(timeout=5000)
                    assert '非阻塞赋值' in a.locator('#note').input_value()
                if route=='assemble/3':
                    a.locator('[data-pick="0-1"]').click()
                    a.locator('[data-pick="1-0"]').click()
                    a.locator('#asCheck').click()
                    assert '本步已通过' in a.locator('#asFeedback').inner_text()
                    assert 'got=3c bad=1' in a.locator('#asPair').inner_text()
                if route=='lesson/edge':
                    a.locator('#edgeScope>summary').click()
                    a.locator('#edgeScope[data-state=ready]').wait_for(timeout=5000)
                    a.locator('[data-action="edgeFlip:2"]').click()
                    a.locator('#edgeScope[data-bits="0100"][data-step="3"]').wait_for(timeout=5000)
                    assert a.locator('#esNumbers b').all_text_contents()==['1','1','0']
                    a.locator('[data-action=edgeReset]').click()
                if route in ('lesson/sv-miso-release','lesson/sv-miso-share'):
                    ns=1411 if route.endswith('release') else 921
                    a.locator(f'#misoTimes [data-time="{ns}"]').click()
                    steps=('Pick00','No0','No1','Yes2') if ns==1411 else ('PickX','Yes0','Yes1','Yes2')
                    for key in (*steps,'Check'):
                        a.locator('#miso'+key).click()
                    a.locator('#misoLab[data-phase=done]').wait_for(timeout=5000)
                if route=='project/spi-master/core-1-3/file-4':
                    assert a.locator('#selectFile').input_value()=='4'
                    assert a.locator('#coBack a').get_attribute('href')=='#/core/1/3'
                    assert a.locator('.debugProject').get_attribute('href')=='#/debug/spi-master/core-1-3/file-4'
                if route=='lesson/spi-echo':
                    a.locator('#sbTx [data-tx="7"]').click()
                    a.locator('#sbGuess').fill('41')
                    a.locator('#sbCheck').click()
                    a.locator('#spiByte[data-checked=right]').wait_for(timeout=5000)
                    assert 'bits=01000001' in a.locator('#sbLine').text_content()
                if route=='workshop/fire/core-1-5':
                    a.locator('#firePreview').click()
                    a.locator('#fireTable[data-state="ready"] [data-vector="4"][data-actual="1"]').click()
                    assert '误放行' in a.locator('#fireExplain').inner_text()
                if route=='lesson/job-fir-signoff':
                    a.locator('[data-fr-line="46"]').click()
                    a.locator('[data-fr-verdict="1"]').click()
                    a.locator('#firReview[data-result="correct"]').wait_for(timeout=5000)
                if route=='lesson/fir4-button':
                    a.locator('#firButtonShort').click()
                    a.locator('#firButtonLab[data-run="short"]').wait_for(timeout=5000)
                if route=='project/fir4':
                    a.locator('#fir4First').click()
                    a.locator('#fir4Lab[data-mode=fault][data-tick="3"]').wait_for(timeout=5000)
                    a.locator('#fir4Txn3').click()
                    a.locator('#fir4Retire').click()
                    a.locator('#fir4Lab[data-tick="8"]').wait_for(timeout=5000)
                if route=='lesson/uvm-pred-hook':
                    a.locator('[data-pred-mode=quiet]').click()
                    a.locator('#predScope[data-mode=quiet]').wait_for(timeout=5000)
                if route=='project/apbsram':
                    a.locator('#apbsramFirst').click()
                    a.locator('#apbsramLab[data-mode=fault][data-tick="36"]').wait_for(timeout=5000)
                    assert 'cell=deadbeef' in a.locator('#apbsramSample').text_content()
                    a.locator('#apbsramRead2').click()
                    assert 'prdata=deadbeef' in a.locator('#apbsramSample').text_content()
                    a.locator('#apbsramNone').click()
                    assert a.locator('#apbsramSeed').input_value()=='76'
                    a.locator('#apbsramCaseN').click()
                    assert 'N_read_returns_wdata' in a.locator('#apbsramEvidence').inner_text()
                if route=='project/spislave':
                    a.locator('#spislaveFirst').click()
                    a.locator('#spislaveLab[data-mode=fault][data-tick="270"]').wait_for(timeout=5000)
                    a.locator('#spislaveStore').click()
                    a.locator('#spislaveLab[data-mode=fault][data-tick="271"]').wait_for(timeout=5000)
                if route=='lesson/uvm-bash-mask':
                    a.locator('[data-bash-case=masked]').click()
                    a.locator('#bsReveal').click()
                    a.locator('#bashScope[data-case=masked] #bsPinPair').wait_for(timeout=5000)
                if route=='project/nec':
                    a.locator('#necFirst').click()
                    a.locator('#necLab[data-mode=fault][data-tick="56250"]').wait_for(timeout=5000)
                if route=='project/apbi2s':
                    a.locator('#apbi2sDiff').click()
                    a.locator('#apbi2sNext').click()
                    a.locator('#apbi2sLab[data-mode=fault][data-step="21"]').wait_for(timeout=5000)
                if route=='lesson/job-apbi2s-coverage':
                    a.locator('#bcInst').click()
                    a.locator('#branchCase[data-view=instance] #bcMeter').filter(has_text='6 / 8').wait_for(timeout=5000)
                    a.locator('[data-bc-judge=scope]').click()
                    a.locator('#bcAnswer[data-correct=true]').wait_for(timeout=5000)
                if route=='lesson/secded-scrub':
                    a.locator('#scrubStale').click()
                    a.locator('#scrubIllegal').click()
                    a.locator('#scrubLab[data-mode=stale][data-tick="28"]').wait_for(timeout=5000)
                if route=='lesson/sv-word-start':
                    a.locator('[data-bw-slot="12"]').click()
                    a.locator('#wordScope[data-got="29"]').wait_for(timeout=5000)
                if route=='lesson/sv-cast-order':
                    a.locator('[data-bw-byte="255"]').click()
                    a.locator('#bwByteDown').click()
                    a.locator('#castOrder[data-byte="254"]').wait_for(timeout=5000)
                if route=='project/secded':
                    a.locator('#secdedOverall').click()
                    a.locator('#secdedLab[data-mask="4000000000"]').wait_for(timeout=5000)
                    a.locator('#secdedDiff').click()
                    a.locator('#secdedLab[data-mode=fault][data-tick="13"]').wait_for(timeout=5000)
                if route=='lesson/objects':
                    if not a.locator('#objectMap').evaluate('el=>el.open'):
                        a.locator('#objectMap > summary').click()
                    a.locator('#objectMap[data-state=ready]').wait_for(timeout=5000)
                if route=='lesson/job-field-migrate':
                    a.locator('#fbMode').select_option('a31')
                    a.locator('[data-fb-tab=irq]').click()
                    a.locator('#fbTolerance').select_option('1')
                    a.locator('#fbPatch').check()
                if route=='lesson/sv-handle-pass':
                    a.locator('[data-hp-group="1"]').click()
                    a.locator('[data-hp-at="0"]').click()
                    assert '12 · 新包' in a.locator('#hpRows').inner_text()
                if route=='workshop/fire':
                    a.locator('#fireJump').click()
                if route=='practice/handle-inout':
                    a.locator('[data-action="predict:2"]').click()
                    a.locator('#hpFeedback[data-state=ready]').wait_for(timeout=5000)
                    assert 'DURING a=8 b=8' in a.locator('#hpFeedback').inner_text()
                if route=='project/vga':
                    a.locator('#vgaFirst').click()
                    a.locator('#vgaLab[data-x="3"][data-y="240"]').wait_for(timeout=5000)
                    a.locator('#vgaDiff').click()
                    a.locator('#vgaLab[data-mode=fault][data-tick="4"]').wait_for(timeout=5000)
                if route=='lesson/sv-pulse-window':
                    a.locator('#pwStart').click()
                    assert a.locator('#pulseWin').get_attribute('data-x')=='656'
                if route=='lesson/job-first-pixel':
                    assert 'rgb=xx' in a.locator('#btRaw').text_content()
                if route=='project/banks':
                    a.locator('#banksDiff').click()
                    a.locator('#banksLab[data-mode=fault][data-tick="5"]').wait_for(timeout=5000)
                    assert a.locator('#banksActual').inner_text()=='0011'
                    a.locator('#banksReuse').click()
                    a.locator('#banksLab[data-mode=normal][data-tick="8"]').wait_for(timeout=5000)
                if route=='project/memuvm':
                    for name,tick in [('Diff',7),('Fail',9),('Hold',10)]:
                        a.locator('#memuvm'+name).click()
                        a.locator(f'#memuvmLab[data-mode=fault][data-tick="{tick}"]').wait_for(timeout=5000)
                if route=='project/mesi':
                    a.locator('#mesiFail').click()
                    a.locator('#mesiLab[data-mode=fault][data-tick="2"] #mesiProof[open]').wait_for(timeout=5000)
                    a.locator('#mesiShared').click()
                    a.locator('#mesiLab[data-mode=normal][data-tick="5"]').wait_for(timeout=5000)
                if route=='lesson/job-bound':
                    a.locator('#wvLength').select_option('6')
                    a.locator('#wvHeader').click()
                    a.locator('#wvSubset').select_option('caught')
                    a.locator('[data-wv-bits="101010"]').click()
                    a.locator('#wvJudge').click()
                    assert '通过' in a.locator('#wvVerdict').inner_text()
                if route=='project/cdcbus':
                    a.locator('#cdcbusDiff').click()
                    a.locator('#cdcbusLab[data-mode=fault][data-tick="11"]').wait_for(timeout=5000)
                    a.locator('#cdcbusFail').click()
                    a.locator('#cdcbusLab[data-mode=fault][data-tick="18"]').wait_for(timeout=5000)
                if route=='lesson/job-cdc-tools':
                    for n in (1,2,8):
                        a.locator(f'[data-cx-seed="{n}"]').click()
                        a.locator('#cxPick').click()
                    a.locator('#cxGrade').click()
                    assert '通过' in a.locator('#cxVerdict').inner_text()
                if route.startswith('practice/fld-'):
                    a.locator('#fldDiff').click()
                    assert a.locator('#fieldLab').get_attribute('data-step')==('2' if route.endswith('-pack') else '3')
                if route=='lesson/job-bank-study':
                    a.locator('#bs33').click()
                    assert a.locator('#bsCycles1').inner_text()=='32 拍'
                    a.locator('#bs5').click()
                    assert a.locator('#bsCycles1').inner_text()=='8 拍'
                if route=='lesson/sv-bank-map':
                    a.locator('#bmPresetAlias').click()
                    a.locator('#bankMap[data-clashes="1"][data-accepts="3"]').wait_for(timeout=5000)
                    a.locator('#bmPresetSpread').click()
                    a.locator('#bankMap[data-clashes="0"][data-accepts="4"]').wait_for(timeout=5000)
                if route=='lesson/job-field-review':
                    a.locator('#irqCase').select_option('11')
                    a.locator('#irqLab[data-step="11"]').wait_for(timeout=5000)
                if route.startswith('practice/vsq-'):
                    a.locator('#vsqDiff').click()
                    assert a.locator('#vseqLab').get_attribute('data-ns')=={'ready':'89','join':'45','stop':'63'}[route[13:]]
                    a.locator('#vsqRead').click()
                    assert a.locator('#vseqLab').get_attribute('data-ns')=='152'
                if route=='lesson/uvm-factory':
                    if not a.locator('#fdGuide').evaluate('d=>d.open'):
                        a.locator('#fdGuide > summary').click()
                    a.locator('#fdCheck').click()
                    a.locator('[data-fd-via=factory]').click()
                if route=='lesson/job-alu-probe':
                    a.locator('[data-ap-test=random_test]').click()
                    a.locator('[data-ap-mode=inline]').click()
                    assert 'AT_RES ns=85 id=2 done=1 result=0052' in a.locator('#apRuns').inner_text()
                if route.startswith('practice/bar-'):
                    a.locator('#barDiff').click()
                    assert a.locator('#barrierLab').get_attribute('data-ns')=={'count':'22','reuse':'106','reset':'25'}[route[13:]]
                if route=='project/credit':
                    a.locator('#creditDiff').click()
                    a.locator('#creditLab[data-mode=fault][data-tick="8"]').wait_for()
                    a.locator('#creditFail').click()
                    assert 'BEAT_MISMATCH' in a.locator('#creditHalt').inner_text()
                    a.locator('[data-c-reset="55"]').click()
                    assert 'A0000002' in a.locator('#creditResetNote').inner_text()
                if route=='lesson/job-credit-selection':
                    a.locator('#cpSample').click()
                    assert a.locator('#cpHits').inner_text()=='52 / 52'
                    assert a.locator('#cpReset').inner_text()=='未包含'
                    a.locator('[data-seed="710"]').check()
                    a.locator('[data-case="order"] select').select_option('issue')
                    a.locator('[data-case="infra"] select').select_option('infra')
                    a.locator('#cpCheck').click()
                    assert '评审通过' in a.locator('#cpVerdict').inner_text()
                if route.startswith('practice/tap-'):
                    a.locator('#tapConsequence').click()
                    assert a.locator('#tapLab').get_attribute('data-tick')=={'route':'2','order':'4','reset':'5'}[route[13:]]
                if route=='project/apbscore':
                    a.locator('#apbscoreDiff').click()
                    a.locator('#apbscoreLab[data-mode=fault][data-tick="8"]').wait_for(timeout=5000)
                    a.locator('#apbscoreFail').click()
                    a.locator('#apbscoreLab[data-mode=fault][data-tick="9"]').wait_for(timeout=5000)
                    assert 'READ_MISMATCH' in a.locator('#apbscoreHalt').inner_text()
                    for key,failed in (('BUG_STRB',3),('BUG_W1C',2),('normal',0)):
                        a.locator('#apbscoreVariant').select_option(key)
                        verdict=a.locator('#apbscoreSummary').inner_text()
                        assert '31 / 31 桶' in verdict and f'{failed} 次失败' in verdict
                if route=='project/vending':
                    a.locator('#vendingDiff').click()
                    a.locator('#vendingLab[data-mode=fault][data-tick="21"]').wait_for(timeout=5000)
                    a.locator('#vendingFail').click()
                    a.locator('#vendingLab[data-mode=fault][data-tick="22"]').wait_for(timeout=5000)
                    assert 'DISPENSE_MISSING tick=22' in a.locator('#vendingHalt').inner_text()
                    assert a.locator('#vendingNext').is_disabled()
                if route=='project/cachewb':
                    a.locator('#cachewbDiff').click()
                    a.locator('#cachewbLab[data-mode=fault][data-tick="15"]').wait_for(timeout=5000)
                    assert 'ack=0' in a.locator('#cachewbExplain').inner_text()
                    a.locator('#cachewbFail').click()
                    a.locator('#cachewbLab[data-mode=fault][data-tick="17"]').wait_for(timeout=5000)
                    assert 'WRITEBACK_ADDRESS tick=17 expected=00000010 actual=00000030 data=11ad33ef' in a.locator('#cachewbHalt').inner_text()
                    assert a.locator('#cachewbNext').is_disabled()
                    a.locator('#cachewbNormal').click()
                    a.locator('#cachewbLab[data-mode=normal][data-tick="17"]').wait_for(timeout=5000)
                    assert a.locator('#cachewbMatrix').get_attribute('data-row')=='6'
                    assert '11AD33EF' in a.locator('#cachewbLookup').inner_text()
                    a.locator('#cachewbMask0').click()
                    assert a.locator('#cachewbMatrix').get_attribute('data-row')=='5'
                    assert '11AD3344' in a.locator('#cachewbLookup').inner_text()
                if route in ('debug/power','debug/router2','debug/syncfifo','debug/uartvote','debug/manchester','debug/cachewb','debug/vending','debug/apbscore','debug/credit','debug/cdcbus','debug/mesi','debug/memuvm','debug/banks','debug/vga','debug/secded','debug/nec','debug/apbi2s','debug/spislave','debug/fir4','debug/apbsram','debug/uvm-alu','debug/uvm-bridge'):
                    project=route.split('/')[1]
                    f=faults[project]
                    answer=f['answer']
                    a.locator(f'[data-action="evidence:{answer}"]').click()
                    a.locator('#ticketLab[data-state=ready]').wait_for(timeout=5000)
                    assert a.locator('#ticketLab mark').text_content()==f['lines'][answer]
                    assert a.locator('#ticketSync').get_attribute('data-sync')=='new'
                    if project=='uvm-bridge':
                        assert '1365' in a.locator('[data-ticket-source="fault"]').inner_text()
                    a.locator('#ticketPreview').click()
                    md=a.locator('#ticketMarkdown').text_content()
                    assert md.startswith('# [教学注错] '+projects[project]['title']) and f['lines'][answer] in md
                    a.keyboard.press('Escape')
                if route.startswith('practice/evt-'):
                    for button,flag in [('Diff','change'),('Read','read'),('Result','report')]:
                        a.locator('#evt'+button).click()
                        assert a.locator('#eventLab').get_attribute('data-'+flag)=='true'
                    a.locator('#evtRaw summary').click()
                    assert 'EVT_CHECK' in a.locator('#evtRaw').inner_text()
                if route=='lesson/sv-funnel':
                    a.locator('#lineageLab > summary').click()
                    a.locator('#lineageLab[data-state=ready] #lineagePins').wait_for(timeout=5000)
                    for tick,choice in [(3,'setup'),(4,'transfer'),(14,'transfer')]:
                        a.locator(f'[data-lineage-tick="{tick}"]').click()
                        a.locator(f'[data-lineage-choice="{choice}"]').click()
                        a.locator(f'#lineageLab[data-tick="{tick}"][data-result=right]').wait_for(timeout=5000)
                    assert '编号 31 成交 2 次' in a.locator('#lineageFeedback').inner_text()
                    a.locator('#lineageLog > summary').click()
                    assert 'TRACE tick=14 ' in a.locator('#lineageRaw').inner_text()
                if route.startswith('bins/'):
                    for mode,last in zip(('starter','reference'),bins[route.split('/')[1]]):
                        if mode=='starter':
                            a.locator('#bnStarter').click()
                        else:
                            a.locator('#bnHint').click()
                            a.locator('.bnHelp summary').click()
                            a.locator('#bnRead').click()
                        correct='true' if mode=='reference' else 'false'
                        a.locator(f'#bnReport[data-mode={mode}][data-correct={correct}]').wait_for(timeout=5000)
                        a.locator('#bnLast').click()
                        a.locator('#bnProof summary').click()
                        assert 'CHECK n='+last in a.locator('#bnProof pre').inner_text()
                        assert a.locator('#bnAttach').count()==0
                if route.startswith('practice/tlm-'):
                    name=route.removeprefix('practice/tlm-')
                    for button,flag in [('Diff','change'),('Read','read'),('Mismatch','mismatch'),('Result','report')]:
                        a.locator('#tlm'+button).click()
                        assert a.locator('#tlmLab').get_attribute('data-'+flag)=='true'
                    for j,expected in enumerate((('A5','3C'),tlm[name])):
                        box=a.locator('.tlmBox').nth(j)
                        assert box.locator('[data-reads] span b').all_text_contents()==list(expected)
                        assert box.locator('[data-used]').get_attribute('data-used')==str(int(j==1 and name=='peek'))
                    a.locator('#tlmRaw summary').click()
                    assert 'TLM_CHECK' in a.locator('#tlmRaw').inner_text()
                if route=='lesson/job-tlm-review':
                    for name in tlm:
                        assert a.locator(f'#main .article a[href="#/practice/tlm-{name}"]').count()>=1
                if route.startswith('practice/fac-'):
                    name=route.split('/')[1]
                    for button,flag in [('Diff','change'),('Create','create'),('Call','call'),('Result','report')]:
                        a.locator('#fac'+button).click()
                        assert a.locator('#factoryLab').get_attribute('data-'+flag)=='true'
                    for i,results in enumerate(factory[name]):
                        actual=a.locator('.facBox').nth(i).locator('[data-site] strong').all_text_contents()
                        assert actual==list(map(str,results)),(name,i,actual)
                    a.locator('#facRaw summary').click()
                    assert '[FAC_CHECK]' in a.locator('#facRaw').inner_text()
                if route=='lesson/job-fac-review':
                    for name in factory:
                        assert a.locator(f'#main .article a[href="#/practice/{name}"]').count()>=1
                if route.startswith('practice/drn-'):
                    end,early,sent=drain[route.removeprefix('practice/drn-')]
                    for button,flag in [('Diff','change'),('Drop','drop'),('Fault','fault'),('Result','report')]:
                        a.locator('#drn'+button).click()
                        assert a.locator('#drainLab').get_attribute('data-'+flag)=='true'
                        if flag=='fault':
                            assert a.locator('#drainLab').get_attribute('data-time')==str(early)
                            a.locator('#drnRaw summary').click()
                            assert '[DRAIN_CHECK]' in a.locator('#drnRaw').inner_text()
                    for j,t in enumerate((end,early)):
                        box=a.locator('.drnBox').nth(j)
                        assert box.get_attribute('data-end')==str(t)
                        assert box.locator('.drnCount strong').all_text_contents()==[str(sent),str(sent-j),str(j)]
                if route=='lesson/job-drain-review':
                    for name in drain:
                        assert a.locator(f'#main .article a[href="#/practice/drn-{name}"]').count()>=1
                if route.startswith('practice/byt-'):
                    q,mirror,reports,trial=byte_cases[route.removeprefix('practice/byt-')]
                    for button,flag in [('Diff','change'),('Pred','pred'),('Check','check'),('Result','report')]:
                        a.locator('#byt'+button).click()
                        assert a.locator('#byteLab').get_attribute('data-'+flag)=='true'
                        if flag=='check':
                            assert '检查失败' in a.locator('.bytBox').last.inner_text()
                            a.locator('#bytRaw summary').click()
                            raw=a.locator('#bytRaw').inner_text()
                            assert f'q={q} mirror={q} reports=1 bad=0' in raw
                            assert f'q={q} mirror={mirror} reports={reports} bad=1' in raw
                            a.locator('#bytCalc summary').click()
                            a.locator('[data-byt-mask="1"]').click()
                            answer=a.locator('#bytAnswer').inner_text()
                            assert '使能 01' in answer and answer.endswith(trial)
                            assert a.locator('#bytRaw').inner_text()==raw
                    assert 'BYTE_CHECK' in a.locator('.bytBox').last.inner_text()
                    assert '[BYTE_CHECK]' in a.locator('#bytRaw').inner_text()
                if route=='lesson/job-byte-review':
                    for name in byte_cases:
                        assert a.locator(f'#main .article a[href="#/practice/byt-{name}"]').count()>=1
                if route.startswith('practice/pck-'):
                    name=route.removeprefix('practice/pck-')
                    wire,first,addr,data=pack_cases[name]
                    host=a.locator('#packLab')
                    a.locator('#pckRaw summary').click()
                    for btn,flag in [('Diff','change'),('Frame','frame'),('Decode','decode'),('Result','report')]:
                        a.locator('#pck'+btn).click()
                        assert host.get_attribute('data-'+flag)=='true'
                        raw=a.locator('#pckRaw>div>div').last.inner_text()
                        if flag=='frame':
                            assert f'count={len(wire)*4} first={wire[:3]} last={wire[-3:]} mismatch={first}' in raw
                            bits=''.join(a.locator('.pckBox').last.locator('.pckBits b').all_text_contents())
                            assert bits.rstrip('·')==f'{int(wire,16):0{len(wire)*4}b}'
                            a.locator('#pckCalc summary').click()
                            mode={'order':'lsb','align':'addr','swap':'data'}[name]
                            a.locator(f'[data-pck-layout="{mode}"]').click()
                            assert a.locator('#pckAnswer strong').last.inner_text()==f'地址 {addr} · 数据 {data.upper()}'
                        if flag=='decode':
                            assert f'used=12 write=1 addr={addr} data={data} bad={int(name=="swap")}' in raw
                        if flag=='report':
                            assert '[PACK_CHECK]' in raw and a.locator('.pckBox[data-bad=true]').count()==1
                if route=='lesson/job-pack-review':
                    for name in pack_cases:
                        assert a.locator(f'#main .article a[href="#/practice/pck-{name}"]').count()>=1
                if route.startswith('practice/lck-'):
                    first,normal,fault,value=lock_cases[route.removeprefix('practice/lck-')]
                    a.locator('#lckDiff').click()
                    assert a.locator('#lockLab').get_attribute('data-at')==str(first)
                    a.locator('#lckGrant').click()
                    assert a.locator('#lockLab').get_attribute('data-at')=='20'
                    assert [box.locator('.lckState b').nth(1).inner_text() for box in a.locator('.lckBox').all()]==[normal,fault]
                    a.locator('#lckRead').click()
                    assert a.locator('#lockLab').get_attribute('data-at')=='25'
                    a.locator('#lckResult').click()
                    assert a.locator('#lockLab').get_attribute('data-report')=='true'
                    assert 'A5 · 25 ns' in a.locator('.lckBox').first.inner_text()
                    assert value+' · 35 ns' in a.locator('.lckBox').last.inner_text()
                    a.locator('#lckRaw summary').click()
                    assert '[LOCK_CHECK]' in a.locator('#lckRaw').inner_text()
                if route=='lesson/job-lock-review':
                    for name in lock_cases:
                        assert a.locator(f'#main .article a[href="#/practice/lck-{name}"]').count()>=1
                if route=='runs/triage':
                    assert a.locator('#trQueue .trCase').count()==len(triage)
                    assert a.locator('#trQueue progress').get_attribute('value')=='0'
                    assert a.locator('#trSelect').input_value()=='gate-build'
                if route in triage:
                    case=triage[route]
                    line,value,action=decisions[case['id']]
                    assert a.locator('#trFeedback .trAnswer').count()==0
                    for selector,source in [('#trLog','log'),('#trCode','code')]:
                        meta=case[source]
                        span=s.course_files[meta['key']].read_text('utf-8-sig').splitlines()[meta['start']-1:meta['end']]
                        shown=a.locator(selector+' [data-row] code').all_text_contents()
                        assert shown==[x or ' ' for x in span],(route,source)
                    a.locator(f'#trLog [data-row="{line}"]').click()
                    assert 'L'+str(line) in a.locator('#trPick').inner_text()
                    a.locator('#trNumber').fill(str(value))
                    a.locator(f'#trActions [data-decide="{action}"]').click()
                    if action=='merge':
                        a.locator('#trGroup').select_option('count-b')
                        a.locator('#trPair .trFocus[data-row="43"]').wait_for(timeout=5000)
                    a.locator('#trCheck').click()
                    a.locator('#triage[data-passed=true] #trFeedback .trAnswer').wait_for(timeout=5000)
                    assert a.locator('#trQueue progress').get_attribute('value')==str(list(triage).index(route)+1)
                    if route==list(triage)[-1]:
                        assert a.locator('#trFinish').is_visible()
                if route.startswith('properties/'):
                    first,last=samples[route.split('/')[1]]
                    a.locator('#prStarter').click()
                    a.locator('#prReport[data-mode=starter][data-state=different]').wait_for(timeout=5000)
                    a.locator('#prHint').click()
                    a.locator('.prRef summary').click()
                    a.locator('#prRead').click()
                    a.locator('#prReport[data-mode=reference][data-state=exact]').wait_for(timeout=5000)
                    for mode in (0,1):
                        a.locator(f'[data-pr-mode="{mode}"]').click()
                        a.locator('#prPlan').click()
                        a.locator(f'#prSample[data-mode="{mode}"][data-tick="{last}"]').wait_for(timeout=5000)
                        a.locator('#prProof summary').click()
                        raw=a.locator('#prProof pre').inner_text()
                        assert f'TRACE tick={last} ' in raw
                        assert ('FAIL tick=' in raw)==bool(mode)
                        if mode:
                            assert f'TRACE tick={first} ' in raw and f'FAIL tick={last} ns={15+10*last}' in raw
                    assert a.locator('#prAttach,#prTicket').count()==0
                if route.startswith('practice/rnd-'):
                    a.locator('#rndSolve').click()
                    a.locator('#rndDiff').click()
                    a.locator('#rndPin').click()
                if route.startswith('constraints/'):
                    a.locator('#csStartLog').click()
                    a.locator('#csReport[data-mode=starter]').wait_for(timeout=5000)
                    assert a.locator('#csVerdict').inner_text() in ('没有解','解集与计划不符')
                    a.locator('#csHint').click()
                    a.locator('.csSolution summary').click()
                    a.locator('#csRefLog').click()
                    a.locator('#csReport[data-mode=reference][data-state=exact]').wait_for(timeout=5000)
                if route=='project/apbtimer':
                    a.locator('#timerDiff').click()
                    assert a.locator('#timerLab').get_attribute('data-tick')=='14'
                if route.startswith('practice/cfg-'):
                    a.locator('#cfgPin').click()
                    assert a.locator('#configLab').get_attribute('data-pin-delta')=='true'
                if route=='runs/signoff':
                    a.locator('[data-sg-case="6"]').click()
                    a.locator('[data-sg-id="6"]').click()
                    assert 'index=7 id=6' in a.locator('.sgEvidence').inner_text()
                    assert 'id=7 op=2' in a.locator('.sgEvidence').inner_text()
                if route=='project/ttt':
                    a.locator('#tttDiff').click()
                    assert a.locator('.tbWrong').count()==3
                    a.locator('#mutationPanel summary').click()
                    a.locator('[data-mut-guess="6"]').click()
                    assert a.locator('.muZero').count()==3
                if route=='project/nmea':
                    a.locator('#holdDiff').click()
                    assert a.locator('#holdLab').get_attribute('data-tick')=='5'
                    a.locator('#seedPanel > summary').click()
                    a.locator('[data-seed-mode="4"]').click()
                    assert a.locator('[data-seed-n="1"]').bounding_box()['x']==a.locator('[data-seed-n="5"]').bounding_box()['x']
                if route=='project/traffic':
                    a.locator('[data-traffic-mode=timing]').click()
                    a.locator('#trafficDiff').click()
                    assert '第 3 步 · 37 ns' in a.locator('.tlStamp').inner_text()
                if route.startswith('scorecode/'):
                    a.locator('#scArchive').click()
                    tick = {'score-fire':3,'score-predict':5,'score-match':6,'score-close':18,'score-all':5}
                    a.locator('#scDetail[data-n="'+str(tick[route.split('/')[1]])+'"]').wait_for()
                    assert a.locator('#scResult [data-beat]').count()==74
                    a.locator('#scSolutionLog').evaluate("b=>b.closest('details').open=true")
                    a.locator('#scSolutionLog').click()
                    a.locator('#scResult[data-origin=solution] #scDetail[data-n="1"]').wait_for()
                if route=='methods/write-copy':
                    a.locator('#methodArchive').click()
                    a.locator('#methodFirst').wait_for()
                print('PASS',route,a.title())
            assert a.locator('#coverageTotal').inner_text()=='8 / 12'
            assert s.batches.history()==[] and not errs,errs
            import subprocess
            subprocess.run([sys.executable,'-X','utf8','-B','research/count.py'],cwd=src,check=True)
            b.close()
            print('PASS',len(paths),'entry points in the extracted package')
    finally:
        s.shutdown()
        s.server_close()
